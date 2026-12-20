"""Stable, strict models for the local store and public SDK."""
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

type Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
type Name = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")]
type Count = Annotated[int, Field(ge=0)]
type Fraction = Annotated[float, Field(ge=0, le=1)]
type Money = Annotated[float, Field(ge=0)]
type Kind = Literal["string", "integer", "number", "boolean", "array", "object"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)


class Result(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
    ERROR = "ERROR"


class State(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    DEFER = "DEFER"
    ESCALATE = "ESCALATE"


class DatasetContract(Model):
    name: Name
    version: Name
    owner: Name
    fields: dict[Name, Kind] = Field(min_length=1)
    allowed_sources: tuple[Name, ...] = Field(min_length=1)
    purposes: tuple[Name, ...] = Field(min_length=1)
    classification: Literal["synthetic", "public", "internal", "restricted"]
    destinations: tuple[Name, ...] = Field(min_length=1)
    required_validators: tuple[Name, ...] = Field(min_length=1)
    truth_field: Name | None = None
    max_contacts_7d: Count | None = None
    freshness_seconds: int = Field(gt=0, le=315360000)
    min_completeness: Fraction = 1
    min_quality: Fraction = 1
    mandatory_conditions: tuple[Literal["whole_batch", "human_review"], ...] = ()
    budget_usd: Money
    policy: Literal["local", "opa"] = "local"


class SourceReference(Model):
    source_id: Name | None
    version: Name | None
    artifact_digest: Digest


class Consent(Model):
    contact_id: Name
    brand: Name
    channel: Name
    purpose: Name
    granted: bool | None


class Attestation(Model):
    source: Name
    version: Name
    authorized: bool | None
    observed_at: AwareDatetime | None
    expected: Name | None = None
    independent_findings: tuple[Name, ...] = ()
    consent: Consent | None = None
    product_eligible: bool | None = None
    contacts_7d: Count | None = None


class Reference(Model):
    records: dict[Digest, Attestation]


class DatasetVersion(Model):
    dataset_version_id: Digest
    pipeline_version: Name
    contract_version: Name
    policy_version: Name
    contract_digest: Digest
    artifact_digest: Digest
    reference_digest: Digest
    pipeline_digest: Digest
    policy_digest: Digest
    validator_digests: dict[Name, Digest]
    rows: Count


class RecordLineage(Model):
    record_id: Name
    record_digest: Digest
    source_reference: SourceReference
    operator: Name
    operator_version: Name | None
    upstream_line: Count | None = None
    upstream_status: Literal["success", "failed", "skipped", "pending", "UNKNOWN"] = "UNKNOWN"


class ValidationResult(Model):
    result: Result
    metric: Fraction | None = None
    confidence_type: Literal["deterministic", "heuristic", "calibrated", "unavailable"] = (
        "deterministic"
    )
    probability: Fraction | None = None
    limitations: tuple[Name, ...] = ()

    @model_validator(mode="after")
    def check_confidence(self) -> "ValidationResult":
        missing = self.result in (Result.UNKNOWN, Result.ERROR)
        if missing != (self.confidence_type == "unavailable"):
            raise ValueError("inconsistent evidence availability")
        if (self.probability is not None) != (self.confidence_type == "calibrated"):
            raise ValueError("only calibrated evidence carries probability")
        if missing and self.metric is not None:
            raise ValueError("missing evidence cannot have a score")
        return self


class Evidence(ValidationResult):
    evidence_id: Digest
    dataset_version_id: Digest
    record_id: Name | None
    validator_id: Name
    validator_version: Name
    source_reference: SourceReference
    observed_at: AwareDatetime
    valid_until: AwareDatetime | None
    supporting_artifact_digest: Digest


class EvidenceAssessment(Model):
    unavailable: tuple[Name, ...]
    contradictions: tuple[Name, ...]
    limitations: tuple[Name, ...]


class PolicyDecision(Model):
    record_id: Name
    state: State
    reasons: tuple[Name, ...]
    assessment: EvidenceAssessment
    quality: Fraction | None
    downstream_risk: Literal["exposure", "misleading_training", "incorrect_use", "unverified",
                             "residual"]
    future_risk: Literal["unauthorized_reuse", "propagated_error", "evidence_gap", "drift"]


class CostRecord(Model):
    validation_usd: Money = 0.0
    llm_calls: Count | None = None
    tokens: Count | None = None


class ExecutionRun(Model):
    run_id: Name
    created_at: AwareDatetime
    dataset: DatasetVersion
    purpose: Name
    destination: Name
    operator: Name
    metadata: dict[Name, Count | Digest | Literal["UNKNOWN"]]
    lineage: tuple[RecordLineage, ...]
    evidence: tuple[Evidence, ...]
    cost: CostRecord
    decisions: tuple[PolicyDecision, ...] = ()
    approved_digest: Digest | None = None


class ReleaseManifest(Model):
    dataset: DatasetVersion
    run_id: Name
    owner: Name
    purpose: Name
    destination: Name
    approved_records: dict[Name, Digest]
    output_digest: Digest
    audit_digest: Digest
    released_at: AwareDatetime
