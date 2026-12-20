"""Describe a proposed use without changing the owner's release requirements."""
from typing import Any

from pydantic import Field

from .configuration import parse
from .files import read
from .models import Model, Name
from .pipeline import Inputs, Pipeline
from .policies import boundary
from .validators import required


class Source(Model):
    adapter: Name
    artifact: str = Field(min_length=1)
    checkpoint: str = ""
    ledger: str = ""


class Profile(Model):
    source: Source
    contract: str = Field(min_length=1)
    reference: str = Field(min_length=1)
    purpose: Name
    destination: Name

    def inputs(self) -> Inputs:
        return Inputs(**self.source.model_dump(), contract=self.contract, truth=self.reference,
                      purpose=self.purpose, destination=self.destination)


def load(path: str) -> Inputs:
    return Profile.model_validate_json(parse(read(path))).inputs()


def plan(pipeline: Pipeline, inputs: Inputs) -> dict[str, Any]:
    """Inspect the effective configuration without creating a run or contacting OPA."""
    loaded = pipeline.load(inputs)
    contract = loaded.contract
    dataset = loaded.snapshot.dataset
    checks = required(contract)
    missing = [key for key in checks if key not in pipeline.validators]
    permitted = boundary(contract, inputs.purpose, inputs.destination)
    return {
        "version": dataset.dataset_version_id,
        "rows": dataset.rows,
        "adapter": inputs.adapter,
        "contract": contract.name,
        "contract_version": contract.version,
        "owner": contract.owner,
        "purpose": inputs.purpose,
        "destination": inputs.destination,
        "policy": contract.policy,
        "mandatory_conditions": contract.mandatory_conditions,
        "validators": checks,
        "missing_validators": missing,
        "use_in_contract": permitted,
        "ready_to_assess": permitted and not missing,
    }
