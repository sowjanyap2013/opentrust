"""Authorization, age and consistency of independent source evidence."""
from datetime import timedelta

from ..models import ValidationResult
from .sdk import Context, unavailable, verdict


def source(ctx: Context) -> ValidationResult:
    ref = ctx.reference
    if ref is None:
        return unavailable("no_attestation")
    if ref.source not in ctx.contract.allowed_sources or ref.authorized is False:
        return verdict(False)
    if ref.authorized is None:
        return unavailable("no_authorization")
    return verdict(True)


def freshness(ctx: Context) -> ValidationResult:
    ref = ctx.reference
    if ref is None or ref.observed_at is None or ref.observed_at > ctx.now:
        return unavailable("invalid_time")
    if ctx.now >= ref.observed_at + timedelta(seconds=ctx.contract.freshness_seconds):
        return unavailable("expired")
    return verdict(True)


def ground_truth(ctx: Context) -> ValidationResult:
    ref = ctx.reference
    field = ctx.contract.truth_field
    if not field or ref is None or ref.expected is None:
        return unavailable("missing_truth")
    return verdict(ctx.row.get(field) == ref.expected)


def contradiction(ctx: Context) -> ValidationResult:
    ref = ctx.reference
    if ref is None or not ref.independent_findings:
        return unavailable("missing_observation")
    claims = set(ref.independent_findings)
    if ref.expected is not None:
        claims.add(ref.expected)
    return verdict(len(claims) == 1)
