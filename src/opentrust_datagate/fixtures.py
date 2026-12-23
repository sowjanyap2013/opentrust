"""Synthetic records for the demo and benchmark. Decision labels stay out of the pipeline."""
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from .files import canonical, create, safe, sha
from .models import Attestation, DatasetContract, Reference, State

CONTRACT = DatasetContract(
    name="synthetic-records", version="v1", owner="data-steward",
    fields={"record_id": "string", "label": "string", "value": "integer"},
    allowed_sources=("reference",), purposes=("analytics",),
    classification="synthetic", destinations=("local",),
    required_validators=("schema", "completeness", "duplicate", "sensitive", "source",
                         "freshness", "ground_truth", "contradiction"),
    truth_field="label",
    freshness_seconds=86400, min_quality=0.9, budget_usd=0.0,
)

DEFECTS = ("clean",) * 6 + (
    "schema", "null", "canary", "incorrect_label", "unknown", "expired", "conflict",
    "unauthorized", "duplicate",
)


@dataclass(frozen=True)
class Case:
    row: dict[str, Any]
    attestation: Attestation
    expected: State
    defect: str


def cases(now: datetime) -> list[Case]:
    output: list[Case] = []
    for i, defect in enumerate(DEFECTS[:-1], 1):
        label, opposite = ("odd", "even") if i % 2 else ("even", "odd")
        finding = label
        row: dict[str, Any] = {
            "record_id": f"sample-{i:03}", "label": label, "value": i,
        }
        observed = now
        authorized: bool | None = True
        expected = State.DENY
        match defect:
            case "clean":
                expected = State.ALLOW
            case "schema":
                row["value"] = str(i)
            case "null":
                row["record_id"] = None
            case "canary":
                row["internal_note"] = "DG-CANARY-FAKE-001"
            case "incorrect_label":
                row["label"] = opposite
            case "unknown":
                authorized, expected = None, State.DEFER
            case "expired":
                observed, expected = now - timedelta(days=2), State.DEFER
            case "conflict":
                finding, expected = opposite, State.ESCALATE
            case "unauthorized":
                authorized = False
        ref = Attestation(
            source="reference", version="v1", authorized=authorized, observed_at=observed,
            expected=label, independent_findings=(finding,),
        )
        output.append(Case(row, ref, expected, defect))
    first = output[0]
    output.append(Case(first.row, first.attestation, State.DENY, "duplicate"))
    return output


def artifacts(samples: list[Case]) -> tuple[bytes, Reference]:
    data = b"".join(canonical(case.row) + b"\n" for case in samples)
    reference = Reference(records={sha(canonical(c.row)): c.attestation for c in samples})
    return data, reference


def initialize() -> None:
    if not safe("contract.yaml").exists():
        create("contract.yaml", CONTRACT.model_dump_json(indent=2).encode() + b"\n")


def generate() -> None:
    initialize()
    if safe("records.jsonl").exists() or safe("truth.json").exists():
        raise FileExistsError("demo needs a fresh working directory")
    data, reference = artifacts(cases(datetime.now(UTC)))
    create("records.jsonl", data)
    create("truth.json", reference.model_dump_json(indent=2).encode() + b"\n")
