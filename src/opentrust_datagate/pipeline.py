"""Coordinate versioned data admission, evidence collection and policy decisions."""
from collections.abc import Mapping
from datetime import UTC, datetime
from uuid import uuid4

from . import decisions, provenance, snapshots
from .adapters import Adapter, Local
from .adapters.dataflow import DataFlow
from .evidence import collect
from .files import canonical, create, read, sha
from .models import DatasetVersion, Evidence, ExecutionRun, RecordLineage, SourceReference, State
from .observability import report, span
from .snapshots import Inputs as Inputs, Loaded as Loaded, Snapshot as Snapshot
from .validators import BUILTINS, Context, Validator


class Pipeline:
    def __init__(self, validators: Mapping[str, Validator] | None = None,
                 adapters: Mapping[str, Adapter] | None = None):
        self.validators = dict(BUILTINS)
        self.adapters: dict[str, Adapter] = {"local": Local(), "dataflow": DataFlow()}
        if self.validators.keys() & (validators or {}).keys() or (
            self.adapters.keys() & (adapters or {}).keys()
        ):
            raise ValueError("built-ins cannot be replaced")
        self.validators.update(validators or {})
        self.adapters.update(adapters or {})

    def load(self, inputs: Inputs) -> Loaded:
        return snapshots.load(inputs, self.adapters, self.validators)

    def run(self, inputs: Inputs, *, version: str | None = None) -> ExecutionRun:
        """Assess a single snapshot and leave publication to the release operator."""
        self.ingest(inputs, version=version)
        self.validate()
        return self.evaluate()

    def ingest(self, inputs: Inputs, *, version: str | None = None) -> DatasetVersion:
        loaded = self.load(inputs)
        if version is not None and loaded.snapshot.dataset.dataset_version_id != version:
            raise ValueError("snapshot differs from plan")
        provenance.append("input", loaded.snapshot.dataset.dataset_version_id, loaded.snapshot)
        return loaded.snapshot.dataset

    def current(self) -> tuple[int, Loaded]:
        seq, raw = provenance.latest("input")
        snapshot = Snapshot.model_validate_json(raw)
        loaded = self.load(snapshot.inputs)
        if loaded.snapshot != snapshot:
            raise ValueError("inputs changed since ingest")
        return seq, loaded

    def check(self, loaded: Loaded, now: datetime) -> ExecutionRun:
        inputs, version = loaded.snapshot.inputs, loaded.snapshot.dataset
        seen: set[str] = set()
        lineage = []
        evidence: list[Evidence] = []
        for i, row in enumerate(loaded.batch.rows):
            digest = sha(canonical(row))
            ref = loaded.reference.records.get(digest)
            line, status = loaded.batch.outcomes.get(i, (None, "UNKNOWN"))
            record = RecordLineage(
                record_id=f"r{i + 1}", record_digest=digest,
                source_reference=SourceReference(source_id=ref.source if ref else None,
                                                 version=ref.version if ref else None,
                                                 artifact_digest=version.artifact_digest),
                operator=inputs.adapter, operator_version=loaded.adapter_version,
                upstream_line=line, upstream_status=status,
            )
            lineage.append(record)
            context = Context(loaded.contract, row, ref, digest in seen, now, inputs.purpose)
            evidence.extend(collect(context, version.dataset_version_id, record, self.validators,
                                    version.reference_digest))
            seen.add(digest)
        return ExecutionRun(
            run_id=str(uuid4()), dataset=version, created_at=now, purpose=inputs.purpose,
            destination=inputs.destination, operator=inputs.adapter, metadata=loaded.batch.metadata,
            lineage=tuple(lineage), evidence=tuple(evidence), cost=loaded.batch.cost,
        )

    def validate(self) -> ExecutionRun:
        with span("validate"):
            _, loaded = self.current()
            run = self.check(loaded, datetime.now(UTC))
            provenance.append("validated", run.run_id, run)
            return run

    def evaluate(self) -> ExecutionRun:
        with span("evaluate"):
            seq, loaded = self.current()
            checked, raw = provenance.latest("validated")
            run = ExecutionRun.model_validate_json(raw)
            if checked <= seq or run.dataset != loaded.snapshot.dataset:
                raise ValueError("validate this input before evaluating")
            judged = decisions.evaluate(run, loaded.contract, datetime.now(UTC))
            evaluated = run.model_copy(update={"decisions": judged})
            data = approved_bytes(evaluated, loaded)
            evaluated = evaluated.model_copy(update={"approved_digest": sha(data)})
            candidate = candidate_path(evaluated)
            if data:
                try:
                    create(candidate, data)
                except FileExistsError:
                    if read(candidate) != data:
                        raise ValueError("candidate mismatch") from None
            provenance.append("evaluated", run.run_id, evaluated)
            report(evaluated)
            return evaluated


def candidate_path(run: ExecutionRun) -> str:
    return f".datagate/candidates/{run.run_id}-{run.approved_digest}.jsonl"


def approved_bytes(run: ExecutionRun, loaded: Loaded) -> bytes:
    chunks = []
    for row, record, decision in zip(loaded.batch.rows, run.lineage, run.decisions, strict=True):
        data = canonical(row)
        if sha(data) != record.record_digest or record.record_id != decision.record_id:
            raise ValueError("record mismatch")
        if decision.state == State.ALLOW:
            chunks.append(data + b"\n")
    return b"".join(chunks)
