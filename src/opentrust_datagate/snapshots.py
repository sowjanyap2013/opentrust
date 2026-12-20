"""Bind a source, owner contract and reference evidence to a reproducible version."""
from collections.abc import Mapping
from dataclasses import dataclass
from inspect import getsourcefile
from pathlib import Path
from typing import Any

from . import __version__, contracts
from .adapters import Adapter, Batch, sidecar_files
from .files import canonical, decode, read, sha
from .models import DatasetContract, DatasetVersion, Model, Name, Reference
from .validators import Validator, required


class Inputs(Model):
    artifact: str = "records.jsonl"
    contract: str = "contract.yaml"
    truth: str = "truth.json"
    purpose: Name = "product-promotion"
    destination: Name = "local"
    adapter: Name = "local"
    checkpoint: str = ""
    ledger: str = ""


class Snapshot(Model):
    inputs: Inputs
    dataset: DatasetVersion


@dataclass
class Loaded:
    snapshot: Snapshot
    contract: DatasetContract
    reference: Reference
    batch: Batch
    adapter_version: str


def code_digest(obj: Any) -> str:
    path = getsourcefile(obj)
    if not path:
        raise ValueError("registration requires digestible Python source")
    return sha(Path(path).read_bytes())


def load(inputs: Inputs, adapters: Mapping[str, Adapter],
         checks: Mapping[str, Validator]) -> Loaded:
    contract_data = read(inputs.contract)
    contract = contracts.load(contract_data)
    truth = read(inputs.truth) if inputs.truth else b'{"records":{}}'
    reference = Reference.model_validate_json(canonical(decode(truth)))
    data = read(inputs.artifact)
    if inputs.adapter not in adapters:
        raise ValueError("unregistered source adapter")
    adapter = adapters[inputs.adapter]
    sidecars = sidecar_files(inputs.checkpoint, inputs.ledger)
    batch = adapter.load(inputs.artifact, data, sidecars)
    root = Path(__file__).parent
    implementation = {f.relative_to(root).as_posix(): sha(f.read_bytes())
                      for f in sorted(root.rglob("*.py"))}
    config = [inputs.adapter, adapter.version, code_digest(type(adapter)), inputs.purpose,
              inputs.destination, batch.metadata, implementation]
    validators = {}
    for key in required(contract):
        validator = checks.get(key)
        if validator:
            validators[key] = sha(canonical([validator.version, code_digest(validator.check)]))
    fields: dict[str, Any] = {
        "pipeline_version": __version__, "contract_version": contract.version,
        "policy_version": "local-v1" if contract.policy == "local" else "local-v1-opa",
        "artifact_digest": sha(data), "contract_digest": sha(contract_data),
        "reference_digest": sha(truth), "pipeline_digest": sha(canonical(config)),
        "policy_digest": sha(canonical([implementation["policies/__init__.py"],
                                         implementation["decisions/__init__.py"],
                                         sha(contract_data)])),
        "rows": len(batch.rows), "validator_digests": validators,
    }
    dataset = DatasetVersion(dataset_version_id=sha(canonical(fields)), **fields)
    return Loaded(Snapshot(inputs=inputs, dataset=dataset), contract, reference, batch,
                  adapter.version)
