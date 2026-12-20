from datetime import datetime

from ..models import Evidence, EvidenceAssessment, Result


def assess(items: dict[str, Evidence], required: tuple[str, ...],
           now: datetime) -> EvidenceAssessment:
    unknown = []
    for key in required:
        item = items.get(key)
        if (item is None or item.result in (Result.UNKNOWN, Result.ERROR)
                or item.observed_at > now
                or item.valid_until is None or item.valid_until <= now):
            unknown.append(key)
    return EvidenceAssessment(
        unavailable=tuple(unknown),
        contradictions=tuple(k for k, e in items.items()
                             if k == "contradiction" and e.result == Result.FAIL),
        limitations=tuple(sorted({x for e in items.values() for x in e.limitations})),
    )
