"""Compare decision paths on identical in-memory batches. No I/O in timed regions."""
from datetime import UTC, datetime
from statistics import median
from time import perf_counter_ns
from typing import Any

from . import __version__, decisions
from .adapters import Batch
from .files import canonical, sha
from .fixtures import CONTRACT, Case, artifacts, cases
from .models import DatasetVersion, Result, State
from .pipeline import Inputs, Loaded, Pipeline, Snapshot
from .validators import Context, completeness, schema, sensitive


def prepare(samples: list[Case]) -> Loaded:
    data, ref = artifacts(samples)
    config = sha(canonical(CONTRACT.model_dump(mode="json")))
    version = DatasetVersion(
        pipeline_version=__version__, contract_version=CONTRACT.version, policy_version="local-v1",
        dataset_version_id=sha(data), artifact_digest=sha(data), contract_digest=config,
        reference_digest=sha(canonical(ref.model_dump(mode="json"))), pipeline_digest=config,
        policy_digest=config, rows=len(samples), validator_digests={},
    )
    return Loaded(Snapshot(inputs=Inputs(), dataset=version), CONTRACT, ref,
                  Batch([s.row for s in samples]), "1")


def classify(method: str, pipeline: Pipeline, loaded: Loaded, now: datetime) -> list[State]:
    if method == "datagate":
        run = pipeline.check(loaded, now)
        return [d.state for d in decisions.evaluate(run, CONTRACT, now)]
    seen: set[str] = set()
    results = []
    for row in loaded.batch.rows:
        key = sha(canonical(row))
        ctx = Context(CONTRACT, row, None, key in seen, now)
        seen.add(key)
        score = float(schema(ctx).result == Result.PASS)
        if method == "weighted":
            score = (0.5 * score + 0.25 * (completeness(ctx).metric or 0)
                     + 0.15 * (not ctx.repeated)
                     + 0.10 * (sensitive(ctx).result == Result.PASS))
        results.append(State.ALLOW if score >= 0.8 else State.DENY)
    return results


def benchmark(repeats: int = 10) -> dict[str, Any]:
    if not 2 <= repeats <= 1000:
        raise ValueError("use 2 to 1000 repetitions")
    now = datetime.now(UTC)
    samples = cases(now)
    batches = [[s] if s.defect != "duplicate" else [samples[0], s] for s in samples]
    prepared = [prepare(batch) for batch in batches]
    valid = [all(c.expected == State.ALLOW for c in batch) for batch in batches]
    oracle = [c for batch in batches for c in batch]
    pipeline = Pipeline()
    report: dict[str, Any] = {"repeats": repeats, "records": len(oracle),
                              "valid_batches": sum(valid), "invalid_batches": valid.count(False)}
    for method in ("schema", "weighted", "datagate"):
        timings = []
        runs = []
        for _ in range(repeats):
            start = perf_counter_ns()
            outcomes = [classify(method, pipeline, loaded, now) for loaded in prepared]
            timings.append((perf_counter_ns() - start) / 1e6)
            runs.append(outcomes)
        first = runs[0]
        states = [x for group in first for x in group]
        accepted = [all(x == State.ALLOW for x in group) for group in first]
        pairs = list(zip(valid, accepted, strict=True))
        records = list(zip(oracle, states, strict=True))
        approved = states.count(State.ALLOW)
        elapsed = median(timings)
        report[method] = {
            "false_accept": pairs.count((False, True)) / valid.count(False),
            "false_reject": pairs.count((True, False)) / sum(valid),
            "canary_leaks": sum(c.defect == "canary" and s == State.ALLOW for c, s in records),
            "defer_rate": states.count(State.DEFER) / len(states),
            "abstain_rate": sum(s in (State.DEFER, State.ESCALATE) for s in states) / len(states),
            "accuracy": sum(c.expected == s for c, s in records) / len(states),
            "median_ms": elapsed, "records_per_second": len(states) * 1000 / elapsed,
            "external_usd_per_approval": sum(p.batch.cost.validation_usd for p in prepared)
            / approved if approved else None,
            "reproducibility": sum(r == first for r in runs[1:]) / (repeats - 1),
        }
    return report
