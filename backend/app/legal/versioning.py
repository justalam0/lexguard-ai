"""Version & effective-date filtering for official policy sources."""

from __future__ import annotations

from datetime import date

from app.models.entities import LegalSource


def _parse_date(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(val[:10])
    except ValueError:
        return None


def is_effective_on(source: LegalSource, as_of: date | None = None) -> bool:
    check = as_of or date.today()
    eff_from = _parse_date(source.effective_from)
    eff_to = _parse_date(source.effective_to)
    if eff_from and check < eff_from:
        return False
    if eff_to and check > eff_to:
        return False
    return True


def filter_active_versions(
    sources: list[LegalSource],
    *,
    as_of: date | None = None,
    include_unknown: bool = False,
) -> list[LegalSource]:
    allowed = {"verified", "unknown"} if include_unknown else {"verified"}
    active = [s for s in sources if s.validity_status in allowed and is_effective_on(s, as_of)]
    active.sort(key=lambda s: (s.validity_status != "verified", s.effective_from or "", s.version))
    return active
