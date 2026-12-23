"""Replay local file eligibility, then model one shared slot. No external effects."""
import json
from collections import Counter
from contextlib import chdir
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory

from opentrust_datagate import contracts
from opentrust_datagate.files import canonical, sha
from opentrust_datagate.models import Attestation, Consent, Reference, State
from opentrust_datagate.pipeline import Inputs, Pipeline

CONTRACT = Path(__file__).with_name("contract.yaml").resolve()
PROPOSALS = {"tutoring": 99, "library": 98, "advising": 97}
PRIOR = 1


def assess(scores, evidence, contract):
    """Each distinct row needs its own digest-bound copy of the same snapshot."""
    rows = [canonical({"subject": "learner-1", "contact_id": "inbox-1", "brand": "campus",
                       "channel": "portal", "purpose": "feedback", "score": score})
            for score in scores]
    reference = Reference(records={sha(row): evidence for row in rows})
    with TemporaryDirectory() as work, chdir(work):
        Path("contract.yaml").write_bytes(contract)
        Path("records.jsonl").write_bytes(b"\n".join(rows) + b"\n")
        Path("truth.json").write_text(reference.model_dump_json(), encoding="utf-8")
        return Pipeline().run(Inputs(purpose="feedback")).decisions


def local_replay():
    grant = Consent(contact_id="inbox-1", brand="campus", channel="portal",
                    purpose="feedback", granted=True)
    evidence = Attestation(source="preference-register", version="v1", authorized=True,
                           observed_at=datetime.now(UTC), expected="learner-1",
                           independent_findings=("learner-1",), consent=grant, contacts_7d=PRIOR)
    scores = list(PROPOSALS.values())
    contract = CONTRACT.read_bytes()
    cap = contracts.load(contract).max_contacts_7d
    if cap != PRIOR + 1:
        raise ValueError("This replay requires exactly one remaining slot")
    separate = [assess([score], evidence, contract)[0] for score in scores]
    combined = assess(scores, evidence, contract)
    duplicate = assess([scores[0]] * 2, evidence, contract)
    at_cap = assess(scores[:1], evidence.model_copy(update={"contacts_7d": cap}), contract)
    eligible = [agent for agent, decision in zip(PROPOSALS, combined, strict=True)
                if decision.state == State.ALLOW]
    return {
        "prior": PRIOR, "limit": cap,
        "separate": [d.state for d in separate],
        "combined": [d.state for d in combined],
        "duplicate": [d.state for d in duplicate],
        "duplicate_reasons": duplicate[1].reasons,
        "at_cap": at_cap[0].state, "at_cap_reasons": at_cap[0].reasons,
        "if_all_acted": PRIOR + len(eligible),
    }, eligible


@dataclass
class Slot:
    """One subject, one fixed window, one operation per agent. Steps are atomic by assumption."""
    held: str | None = None
    charged: str | None = None
    revoked: bool = False

    def reserve(self, agent):
        if self.revoked or self.held is not None or self.charged is not None:
            return False
        self.held = agent
        return True

    def release(self, agent):
        if self.revoked or self.held != agent:
            return False
        self.held = None
        self.charged = agent
        return True

    def revoke(self):
        self.revoked = True
        self.held = None


def interleavings(agents):
    """Compare a cached check with a reservation under every check-before-release order."""
    events = [(agent, step) for agent in agents for step in ("check", "release")]
    cached, reserved = Counter(), Counter()
    for order in permutations(events):
        if any(order.index((a, "check")) > order.index((a, "release")) for a in agents):
            continue
        slot = Slot()
        allowed = set()
        cached_count = reserved_count = 0
        for agent, step in order:
            if step == "check":
                if cached_count == 0:
                    allowed.add(agent)
                slot.reserve(agent)
            else:
                cached_count += agent in allowed
                reserved_count += slot.release(agent)
        cached[cached_count] += 1
        reserved[reserved_count] += 1

    def summarize(counts):
        return {"releases_per_order": dict(sorted(counts.items())),
                "overruns": sum(n for releases, n in counts.items() if releases > 1)}

    return {"orders": cached.total(), "cached": summarize(cached), "reserved": summarize(reserved)}


def failure_controls(first, second):
    """Separate traces outside the 90 orders. The charged principal owns reconciliation."""
    withdrawn = Slot()
    withdrawn.reserve(first)
    withdrawn.revoke()

    uncertain = Slot()
    uncertain.reserve(first)
    uncertain.release(first)
    # No acknowledgment arrives. A timeout gives no evidence that the effect failed.
    return {
        "released_after_revocation": withdrawn.release(first),
        "missing_ack": {
            "repeated_release": uncertain.release(first),
            "replacement_reserved": uncertain.reserve(second),
            "reconciliation_owner": uncertain.charged,
        },
    }


def replay():
    local, agents = local_replay()
    if len(agents) != 3:
        raise ValueError("The three-agent experiment requires three locally eligible requests")
    slot = Slot()
    decisions = {}
    for agent in agents:
        decisions[agent] = "RESERVED" if slot.reserve(agent) else "DEFER"
    return {"local": local, "first_arrival": decisions, "model": interleavings(agents),
            "controls": failure_controls(agents[0], agents[1])}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
