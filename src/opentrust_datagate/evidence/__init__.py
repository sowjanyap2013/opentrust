from collections.abc import Mapping
from datetime import timedelta
from time import perf_counter

from ..files import canonical, sha
from ..models import Evidence, RecordLineage, Result, ValidationResult
from ..observability import observe
from ..validators import BUILTINS, Context, Validator, required, unavailable


def collect(ctx: Context, version: str, lineage: RecordLineage, registry: Mapping[str, Validator],
            reference_digest: str) -> list[Evidence]:
    results = []
    ttl = timedelta(seconds=ctx.contract.freshness_seconds)
    expires = ctx.now + ttl
    if ctx.reference and ctx.reference.observed_at:
        expires = min(expires, ctx.reference.observed_at + ttl)
    for key in required(ctx.contract):
        validator = registry.get(key)
        start = perf_counter()
        try:
            result = (ValidationResult.model_validate(validator.check(ctx)) if validator
                      else unavailable("validator_missing"))
        except Exception:
            result = unavailable("validator_error", Result.ERROR)
        observe("validator.seconds", perf_counter() - start,
                validator=key if key in BUILTINS else "custom")
        support = sha(canonical([lineage.record_digest, reference_digest, version]))
        identifier = sha(canonical([version, lineage.record_id, key, ctx.now.isoformat(),
                                    result.model_dump(mode="json")]))
        results.append(Evidence(
            evidence_id=identifier, dataset_version_id=version, record_id=lineage.record_id,
            validator_id=key, validator_version=validator.version if validator else "UNKNOWN",
            source_reference=lineage.source_reference, observed_at=ctx.now, valid_until=expires,
            supporting_artifact_digest=support, **result.model_dump(),
        ))
    return results
