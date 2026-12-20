"""Evaluate a sealed run without reading generator instructions or running validators."""
from collections import defaultdict
from datetime import datetime

from ..models import DatasetContract, Evidence, ExecutionRun, PolicyDecision, Result, State
from ..policies import authorize, boundary
from ..assessment import assess
from ..validators import required


def quality(item: Evidence) -> float:
    if item.result != Result.PASS:
        return 0.0
    return item.metric if item.metric is not None else 1.0


def evaluate(run: ExecutionRun, contract: DatasetContract,
             now: datetime) -> tuple[PolicyDecision, ...]:
    grouped: dict[str, dict[str, Evidence]] = defaultdict(dict)
    for item in run.evidence:
        if (not item.record_id or item.dataset_version_id != run.dataset.dataset_version_id
                or item.validator_id in grouped[item.record_id]):
            raise ValueError("inconsistent evidence binding")
        grouped[item.record_id][item.validator_id] = item

    decisions = []
    checks = required(contract)
    external: State | None = None
    for record in run.lineage:
        items = grouped[record.record_id]
        assessment = assess(items, checks, now)
        failures = [k for k in checks if k in items and items[k].result == Result.FAIL
                    and k != "contradiction"]
        if not boundary(contract, run.purpose, run.destination):
            failures.append("boundary")
        if run.cost.validation_usd > contract.budget_usd:
            failures.append("budget")
        if record.upstream_status in ("failed", "skipped"):
            failures.append("upstream")
        unknown = list(assessment.unavailable)
        if record.upstream_status == "pending":
            unknown.append("pending")
        score = None if unknown else sum(quality(items[k]) for k in checks) / len(checks)
        review = list(assessment.contradictions)
        if "human_review" in contract.mandatory_conditions:
            review.append("human_review")
        if failures:
            state, reasons = State.DENY, failures
        elif review:
            state, reasons = State.ESCALATE, review
        elif unknown:
            state, reasons = State.DEFER, unknown
        elif score is None or score < contract.min_quality:
            state, reasons = State.DENY, ["quality"]
        else:
            if external is None:
                external = authorize(contract, run.purpose, run.destination,
                                     items["source"].result == Result.PASS)
            state = external
            reasons = [] if state == State.ALLOW else ["policy"]
        exposure = bool(set(failures) & {"source", "sensitive", "boundary", "consent"})
        decisions.append(PolicyDecision(
            record_id=record.record_id, state=state, reasons=tuple(reasons),
            assessment=assessment, quality=score,
            downstream_risk=("exposure" if exposure
                             else "incorrect_use" if failures or review
                             else "unverified" if state != State.ALLOW else "residual"),
            future_risk=("unauthorized_reuse" if exposure else "propagated_error"
                         if failures or review else "evidence_gap" if state != State.ALLOW
                         else "drift"),
        ))
    if "whole_batch" in contract.mandatory_conditions and any(
        d.state != State.ALLOW for d in decisions
    ):
        return tuple(d.model_copy(update={"state": State.DEFER, "reasons": ("whole_batch",),
                                          "downstream_risk": "unverified",
                                          "future_risk": "evidence_gap"})
                     if d.state == State.ALLOW else d for d in decisions)
    return tuple(decisions)
