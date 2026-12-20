"""Read only DataFlow v1 artifacts. No DataFlow code, state migration or replay."""
from typing import Literal

from pydantic import Field

from ..files import canonical, decode, sha
from ..models import Count, Digest, Model
from . import Batch, rows

UPSTREAM = "3025ae6a7928ce08203ad93860d07de69e3ed061"


class Checkpoint(Model):
    version: Literal[1]
    identity: Digest
    step: Count
    batch: Count
    files: dict[str, Count | None] = Field(min_length=1)


class Report(Model):
    schema_version: Literal[1]
    identity: Digest
    input: Count
    success: Count
    failed: Count
    skipped: Count
    pending: Count
    attempts: Count
    complete: bool


class Outcome(Model):
    status: Literal["success", "failed", "skipped", "pending"]
    line: int = Field(gt=0)
    source: str
    attempts: Count
    stage: str | None
    code: str | None


class DataFlow:
    version = "1"

    def load(self, path: str, data: bytes, sidecars: dict[str, bytes]) -> Batch:
        batch = Batch(rows(path, data), {"checkpoint": "UNKNOWN", "ledger": "UNKNOWN",
                                         "upstream_operator": "UNKNOWN",
                                         "upstream_version": "UNKNOWN"})
        if "checkpoint" in sidecars:
            raw = sidecars["checkpoint"]
            cp = Checkpoint.model_validate_json(canonical(decode(raw)))
            if cp.step > len(cp.files) or (cp.step == len(cp.files) and cp.batch):
                raise ValueError("invalid checkpoint cursor")
            batch.metadata.update(checkpoint=sha(raw), checkpoint_identity=cp.identity,
                                  step=cp.step, batch=cp.batch)
        if "ledger" in sidecars:
            raw = sidecars["ledger"]
            report = Report.model_validate_json(canonical(decode(raw)))
            if (report.input != report.success + report.failed + report.skipped + report.pending
                    or report.complete != (report.pending == 0)):
                raise ValueError("inconsistent ledger")
            batch.metadata.update(ledger=sha(raw), ledger_identity=report.identity,
                                  attempts=report.attempts, success=report.success,
                                  failed=report.failed, skipped=report.skipped, pending=report.pending)
        for index, row in enumerate(batch.rows):
            if "generation_outcome" in row:
                outcome = Outcome.model_validate(row.pop("generation_outcome"))
                batch.outcomes[index] = (outcome.line, outcome.status)
        return batch
