"""Public validator API and the checks available to owner contracts."""
from ..models import DatasetContract
from .audience import consent, eligibility, frequency
from .quality import completeness, duplicate, schema, sensitive
from .reference import contradiction, freshness, ground_truth, source
from .sdk import Context as Context, Validator as Validator
from .sdk import unavailable as unavailable, verdict as verdict

BASELINE = ("source", "freshness", "sensitive", "schema", "completeness", "duplicate")

BUILTINS = {
    "schema": Validator("1", schema),
    "completeness": Validator("1", completeness),
    "duplicate": Validator("1", duplicate),
    "sensitive": Validator("1", sensitive),
    "source": Validator("1", source),
    "freshness": Validator("1", freshness),
    "ground_truth": Validator("2", ground_truth),
    "contradiction": Validator("1", contradiction),
    "consent": Validator("1", consent),
    "eligibility": Validator("1", eligibility),
    "frequency": Validator("1", frequency),
}


def required(contract: DatasetContract) -> tuple[str, ...]:
    return tuple(dict.fromkeys((*BASELINE, *contract.required_validators)))
