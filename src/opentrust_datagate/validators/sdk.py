"""Trusted in-process SDK. Contracts select IDs, never Python import paths."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..models import Attestation, DatasetContract, Result, ValidationResult


@dataclass(frozen=True)
class Context:
    contract: DatasetContract
    row: dict[str, Any]
    reference: Attestation | None
    repeated: bool
    now: datetime
    purpose: str | None = None


@dataclass(frozen=True)
class Validator:
    version: str
    check: Callable[[Context], ValidationResult]


def unavailable(code: str, outcome: Result = Result.UNKNOWN) -> ValidationResult:
    return ValidationResult(result=outcome, confidence_type="unavailable", limitations=(code,))


def verdict(ok: bool) -> ValidationResult:
    return ValidationResult(result=Result.PASS if ok else Result.FAIL)
