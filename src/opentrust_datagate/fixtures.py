"""Synthetic CRM and billing records. Decision labels stay out of the pipeline."""
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from .files import canonical, create, safe, sha
from .models import Attestation, Consent, DatasetContract, Reference, State

CONTRACT = DatasetContract(
    name="customer-unification", version="v1", owner="customer-data-steward",
    fields={"customer_id": "string", "crm_id": "string", "billing_id": "string",
            "contact_id": "string", "brand": "string", "channel": "string",
            "purpose": "string", "product": "string", "recommendation_score": "integer"},
    allowed_sources=("customer-master",), purposes=("product-promotion",),
    classification="synthetic", destinations=("local",),
    required_validators=("schema", "completeness", "duplicate", "sensitive", "source",
                         "freshness", "ground_truth", "contradiction", "consent",
                         "eligibility", "frequency"),
    truth_field="customer_id", max_contacts_7d=2,
    freshness_seconds=86400, min_quality=0.9, budget_usd=0.0,
)

DEFECTS = ("clean",) * 6 + (
    "schema", "null", "canary", "incorrect_link", "unknown", "expired", "conflict",
    "unauthorized", "withdrawn", "service_only", "missing_consent", "ineligible", "limit",
    "duplicate",
)


@dataclass(frozen=True)
class Case:
    row: dict[str, Any]
    attestation: Attestation
    expected: State
    defect: str


def cases(now: datetime) -> list[Case]:
    # Compile candidate profiles by account key. The steward checks the resulting
    # identity against the master index and a separate billing observation.
    keys = [f"A{i:03}" for i in range(1, len(DEFECTS))]
    master = {key: f"C{i:03}" for i, key in enumerate(keys, 1)}
    crm = {
        key: {"crm_id": f"CRM-{i}", "contact_id": f"CP-{i}",
              "channel": "email" if i % 2 else "sms",
              "brand": "retail" if i % 3 else "business"}
        for i, key in enumerate(keys, 1)
    }
    billing = {
        key: (f"BILL-{1000 + i}", f"C{i:03}") for i, key in enumerate(keys, 1)
    }
    output: list[Case] = []
    for key, defect in zip(keys, DEFECTS[:-1], strict=True):
        profile = crm[key]
        billing_id, billing_customer = billing[key]
        row: dict[str, Any] = {
            **profile, "billing_id": billing_id, "customer_id": billing_customer,
            "product": "savings", "purpose": "product-promotion", "recommendation_score": 99,
        }
        observed = now
        authorized: bool | None = True
        expected = State.DENY
        match defect:
            case "clean":
                expected = State.ALLOW
            case "schema":
                row["recommendation_score"] = "high"
            case "null":
                row["billing_id"] = None
            case "canary":
                row["internal_note"] = "DG-CANARY-FAKE-001"
            case "incorrect_link":
                row["customer_id"] = "C999"
            case "unknown":
                authorized, expected = None, State.DEFER
            case "expired":
                observed, expected = now - timedelta(days=2), State.DEFER
            case "conflict":
                billing_customer, expected = "C888", State.ESCALATE
            case "unauthorized":
                authorized = False
            case "missing_consent":
                expected = State.DEFER

        grant = Consent(
            contact_id=profile["contact_id"], brand=profile["brand"], channel=profile["channel"],
            purpose="account-service" if defect == "service_only" else "product-promotion",
            granted=defect != "withdrawn",
        )
        ref = Attestation(
            source="customer-master", version="v1", authorized=authorized, observed_at=observed,
            expected=master[key], independent_findings=(billing_customer,),
            consent=None if defect == "missing_consent" else grant,
            product_eligible=defect != "ineligible", contacts_7d=2 if defect == "limit" else 1,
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
