"""Statistiques par catégorie (calculées en mémoire à partir des lectures de la base)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

RECENT_DAYS = 183   # moins de 6 mois
OLD_DAYS = 3 * 365  # plus de 3 ans


@dataclass
class Row:
    name: str
    titles: int = 0
    recent: int = 0
    old: int = 0
    never: int = 0
    to_check: int = 0


def compute(entries, categories: dict[int, str], first_entry: dict, last_broadcast: dict,
            media_with_issues: set[int], now: datetime | None = None):
    """Retourne (lignes par catégorie, ligne Total en titres différents)."""
    now = now or datetime.now()
    recent_limit = now - timedelta(days=RECENT_DAYS)
    old_limit = now - timedelta(days=OLD_DAYS)
    rows: dict[int, Row] = {}
    for e in entries:
        r = rows.setdefault(e.category_id, Row(categories.get(e.category_id, str(e.category_id))))
        r.titles += 1
        if e.entered and e.entered >= recent_limit:
            r.recent += 1
        if e.entered and e.entered < old_limit:
            r.old += 1
        if e.media_id not in last_broadcast:
            r.never += 1
        if e.media_id in media_with_issues:
            r.to_check += 1

    total = Row("Total (titres différents)")
    for mid in {e.media_id for e in entries}:
        total.titles += 1
        d = first_entry.get(mid)
        if d and d >= recent_limit:
            total.recent += 1
        if d and d < old_limit:
            total.old += 1
        if mid not in last_broadcast:
            total.never += 1
        if mid in media_with_issues:
            total.to_check += 1
    ordered = sorted(rows.values(), key=lambda r: r.name.lower())
    return ordered, total
