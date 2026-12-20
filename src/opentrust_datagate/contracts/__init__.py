"""Owner-defined release requirements."""
from ..configuration import parse
from ..models import DatasetContract


def load(data: bytes) -> DatasetContract:
    return DatasetContract.model_validate_json(parse(data))
