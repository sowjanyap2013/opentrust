"""All user-selected filenames are relative to a trusted local work directory."""
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
from typing import Any


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def decode(data: bytes) -> Any:
    result = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    canonical(result)  # Reject non-finite numbers and unpaired surrogates.
    return result


def safe(name: str) -> Path:
    parts = name.replace("\\", "/").split("/")
    path = Path.cwd()
    for part in parts:
        if (
            not part or part in (".", "..") or ":" in part or part.endswith((" ", "."))
            or PureWindowsPath(part).is_reserved() or any(ord(c) < 32 for c in part)
        ):
            raise ValueError("unsafe path")
        path /= part
        if path.is_symlink() or path.is_junction():
            raise ValueError("links are forbidden")
    if not path.resolve().is_relative_to(Path.cwd()):
        raise ValueError("outside work directory")
    return path


def read(name: str) -> bytes:
    path = safe(name)
    if not path.is_file() or path.stat().st_size > 32 * 1024**2:
        raise ValueError("missing or oversized file")
    return path.read_bytes()


def create(name: str, data: bytes) -> None:
    path = safe(name)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0),
                           0o600), "wb") as stream:
        stream.write(data)
