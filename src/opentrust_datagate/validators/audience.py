"""Checks specific to customer outreach."""
from ..models import ValidationResult
from .sdk import Context, unavailable, verdict


def consent(ctx: Context) -> ValidationResult:
    grant = ctx.reference.consent if ctx.reference else None
    if grant is None or grant.granted is None or not ctx.purpose:
        return unavailable("missing_consent")
    return verdict(
        grant.granted and grant.purpose == ctx.purpose == ctx.row.get("purpose")
        and grant.channel == ctx.row.get("channel")
        and grant.contact_id == ctx.row.get("contact_id")
        and grant.brand == ctx.row.get("brand")
    )


def eligibility(ctx: Context) -> ValidationResult:
    if ctx.reference is None or ctx.reference.product_eligible is None:
        return unavailable("missing_eligibility")
    return verdict(ctx.reference.product_eligible)


def frequency(ctx: Context) -> ValidationResult:
    cap = ctx.contract.max_contacts_7d
    if cap is None or ctx.reference is None or ctx.reference.contacts_7d is None:
        return unavailable("missing_frequency_data")
    return verdict(ctx.reference.contacts_7d < cap)
