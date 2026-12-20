"""Structural and content checks shared across datasets."""
from ..files import canonical
from ..models import Result, ValidationResult
from .sdk import Context, verdict


def schema(ctx: Context) -> ValidationResult:
    kinds: dict[type, str] = {str: "string", int: "integer", float: "number", bool: "boolean",
             list: "array", dict: "object"}
    for field, expected in ctx.contract.fields.items():
        actual = kinds.get(type(ctx.row.get(field)))
        if actual != expected and not (actual == "integer" and expected == "number"):
            return verdict(False)
    return verdict(True)


def completeness(ctx: Context) -> ValidationResult:
    values = [ctx.row.get(key) for key in ctx.contract.fields]
    filled = sum(v is not None and (not isinstance(v, str) or bool(v.strip()))
                 and v != [] and v != {} for v in values)
    ratio = filled / len(values)
    return ValidationResult(result=Result.PASS if ratio >= ctx.contract.min_completeness
                            else Result.FAIL, metric=ratio)


def sensitive(ctx: Context) -> ValidationResult:
    hit = b"DG-CANARY-" in canonical(ctx.row).upper()
    return ValidationResult(result=Result.FAIL if hit else Result.PASS,
                            confidence_type="heuristic", limitations=("fixture_markers_only",))


def duplicate(ctx: Context) -> ValidationResult:
    return verdict(not ctx.repeated)
