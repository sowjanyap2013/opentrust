"""A trusted adapter returns plain data plus bounded execution facts."""
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any, Protocol

from ..files import canonical, decode, read
from ..models import CostRecord


@dataclass
class Batch:
    rows: list[dict[str, Any]]
    metadata: dict[str, Any] = field(default_factory=dict)
    outcomes: dict[int, tuple[int, Any]] = field(default_factory=dict)
    cost: CostRecord = field(default_factory=CostRecord)


class Adapter(Protocol):
    version: str

    def load(self, path: str, data: bytes, sidecars: dict[str, bytes]) -> Batch: ...


def rows(path: str, data: bytes) -> list[dict[str, Any]]:
    match Path(path).suffix:
        case ".jsonl":
            result = [decode(line) for line in data.splitlines()]
        case ".parquet":
            import pyarrow.parquet as pq

            table = pq.ParquetFile(BytesIO(data))
            if table.metadata.num_rows > 100_000:
                raise ValueError("too many records")
            if len(set(table.schema_arrow.names)) != len(table.schema_arrow.names):
                raise ValueError("duplicate fields")
            result = decode(canonical(table.read().to_pylist()))
        case _:
            raise ValueError("unsupported artifact")
    if not 0 < len(result) <= 100_000 or not all(isinstance(r, dict) for r in result):
        raise ValueError("expected a nonempty dataset of objects")
    return result


class Local:
    version = "1"

    def load(self, path: str, data: bytes, sidecars: dict[str, bytes]) -> Batch:
        if sidecars:
            raise ValueError("unexpected sidecar")
        return Batch(rows(path, data))


def sidecar_files(checkpoint: str, ledger: str) -> dict[str, bytes]:
    return {k: read(v) for k, v in {"checkpoint": checkpoint, "ledger": ledger}.items() if v}
