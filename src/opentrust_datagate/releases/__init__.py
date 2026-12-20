"""No replacement or partial visibility. A release is a complete directory."""
import re
from datetime import UTC, datetime
from uuid import uuid4

from .. import decisions, provenance
from ..files import canonical, create, read, safe, sha
from ..models import ExecutionRun, ReleaseManifest, State
from ..observability import span
from ..pipeline import Pipeline, approved_bytes, candidate_path


def directory(version: str) -> str:
    if not re.fullmatch("[a-f0-9]{64}", version):
        raise ValueError("bad version")
    return f".datagate/releases/{version}"


def approved(run: ExecutionRun) -> dict[str, str]:
    return {r.record_id: r.record_digest
            for r, d in zip(run.lineage, run.decisions, strict=True) if d.state == State.ALLOW}


def verify(version: str) -> ReleaseManifest:
    root = directory(version)
    raw = read(f"{root}/manifest.json")
    if provenance.latest("release", version)[1] != raw:
        raise ValueError("manifest mismatch")
    manifest = ReleaseManifest.model_validate_json(raw)
    audit = provenance.latest("evaluated", manifest.run_id, manifest.audit_digest)[1]
    run = provenance.read_evaluation(audit)
    data = read(f"{root}/data.jsonl")
    if (manifest.dataset.dataset_version_id != version or manifest.dataset != run.dataset
            or manifest.audit_digest != sha(audit) or manifest.output_digest != sha(data)
            or run.approved_digest != manifest.output_digest
            or not manifest.approved_records or manifest.approved_records != approved(run)
            or [sha(line) for line in data.splitlines()] != list(approved(run).values())
            or read(f"{root}/openlineage.json") != canonical(
                provenance.lineage_event(run, manifest, manifest.released_at))):
        raise ValueError("release integrity check failed")
    return manifest


def publish(pipeline: Pipeline, artifact: str = "", *,
            run_id: str | None = None) -> ReleaseManifest:
    with span("release"):
        seq, loaded = pipeline.current()
        checked, _ = provenance.latest("validated")
        decided, audit = provenance.latest("evaluated")
        run = ExecutionRun.model_validate_json(audit)
        if run_id is not None and run.run_id != run_id:
            raise ValueError("evaluation differs from requested run")
        if (not seq < checked < decided or run.dataset != loaded.snapshot.dataset
                or not approved(run)):
            raise ValueError("no current approval")
        data = read(artifact or candidate_path(run))
        if sha(data) != run.approved_digest or data != approved_bytes(run, loaded):
            raise ValueError("artifact differs from approval")
        version = run.dataset.dataset_version_id
        root = directory(version)
        if safe(root).exists():
            existing = verify(version)
            if existing.output_digest != sha(data):
                raise ValueError("immutable version conflict")
            return existing
        now = datetime.now(UTC)
        if decisions.evaluate(run, loaded.contract, now) != run.decisions:
            raise ValueError("policy or freshness changed")
        manifest = ReleaseManifest(
            dataset=run.dataset, run_id=run.run_id, owner=loaded.contract.owner,
            purpose=run.purpose, destination=run.destination, approved_records=approved(run),
            output_digest=sha(data), audit_digest=sha(audit), released_at=now,
        )
        staging = f".datagate/releases/.stage-{uuid4()}"
        create(f"{staging}/data.jsonl", data)
        create(f"{staging}/manifest.json", canonical(manifest.model_dump(mode="json")))
        create(f"{staging}/openlineage.json", canonical(provenance.lineage_event(run, manifest, now)))
        provenance.append("release", version, manifest)
        safe(staging).rename(safe(root))
        return verify(version)


def compare(left: str, right: str) -> dict[str, object]:
    a, b = verify(left), verify(right)
    before, after = set(a.approved_records.values()), set(b.approved_records.values())
    return {"added": sorted(after - before), "removed": sorted(before - after),
            "policy_changed": a.dataset.policy_digest != b.dataset.policy_digest,
            "contract_changed": a.dataset.contract_digest != b.dataset.contract_digest,
            "source_changed": a.dataset.artifact_digest != b.dataset.artifact_digest}
