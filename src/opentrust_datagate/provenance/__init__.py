"""Append-only snapshots under the local operator's trust boundary."""
import sqlite3
from contextlib import closing
from datetime import datetime
from typing import Any

from ..files import canonical, decode, safe, sha
from ..models import EvidenceAssessment, ExecutionRun, Model, PolicyDecision, ReleaseManifest


def connect() -> sqlite3.Connection:
    path = safe(".datagate/state.sqlite")
    path.parent.mkdir(mode=0o700, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS events "
               "(seq INTEGER PRIMARY KEY, kind TEXT, key TEXT, payload BLOB, digest TEXT)")
    return db


def append(kind: str, key: str, model: Model) -> None:
    payload = canonical(model.model_dump(mode="json"))
    with closing(connect()) as db, db:
        db.execute("INSERT INTO events(kind,key,payload,digest) VALUES(?,?,?,?)",
                   (kind, key, payload, sha(payload)))


def latest(kind: str, key: str | None = None, digest: str | None = None) -> tuple[int, bytes]:
    with closing(connect()) as db:
        row = db.execute("SELECT seq,payload,digest FROM events WHERE kind=? "
                         "AND (? IS NULL OR key=?) AND (? IS NULL OR digest=?) "
                         "ORDER BY seq DESC LIMIT 1", (kind, key, key, digest, digest)).fetchone()
    if not row or sha(row[1]) != row[2]:
        raise ValueError("missing or corrupt audit entry")
    return row[0], row[1]


def read_evaluation(payload: bytes) -> ExecutionRun:
    """Read historical decisions without changing the bytes pinned by a release."""
    data = decode(payload)
    for decision in data["decisions"]:
        if "assessment" in decision:
            continue
        # Older decisions stored the same assessment under a different field name.
        extra = decision.keys() - PolicyDecision.model_fields.keys()
        if len(extra) == 1:
            key = extra.pop()
            value = decision[key]
            if isinstance(value, dict) and value.keys() == EvidenceAssessment.model_fields.keys():
                decision["assessment"] = decision.pop(key)
    return ExecutionRun.model_validate_json(canonical(data))


def lineage_event(run: ExecutionRun, manifest: ReleaseManifest,
                  timestamp: datetime) -> dict[str, Any]:
    def dataset(name: str) -> dict[str, str]:
        return {"namespace": "datagate://local", "name": name}

    return {
        "eventType": "COMPLETE", "eventTime": timestamp.isoformat(),
        "run": {"runId": run.run_id},
        "job": dataset("release"),
        "producer": f"urn:opentrust:datagate:{run.dataset.pipeline_version}",
        "schemaURL": "https://openlineage.io/spec/2-0-2/OpenLineage.json#/definitions/RunEvent",
        "inputs": [dataset(run.dataset.artifact_digest)],
        "outputs": [dataset(manifest.output_digest)],
    }
