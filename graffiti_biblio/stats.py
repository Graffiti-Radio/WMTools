"""Statistiques par catégorie (calculées en mémoire à partir des lectures de la base)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

RECENT_DAYS = 183   # moins de 6 mois
OLD_DAYS = 3 * 365  # plus de 3 ans


@dataclass
class Row:
    name: str
    cid: int | None = None  # None = ligne Total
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
        r = rows.setdefault(e.category_id, Row(categories.get(e.category_id, str(e.category_id)), e.category_id))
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


def members(entries, first_entry: dict, last_broadcast: dict, media_with_issues: set[int],
            key: str, cid: int | None = None, now: datetime | None = None) -> set[int]:
    """Fiches derrière un chiffre des statistiques (même règle de calcul que compute).

    key : titles, recent, old, never ou to_check ; cid : une catégorie, ou None pour le total."""
    now = now or datetime.now()
    recent_limit = now - timedelta(days=RECENT_DAYS)
    old_limit = now - timedelta(days=OLD_DAYS)
    out: set[int] = set()
    if cid is None:
        for mid in {e.media_id for e in entries}:
            d = first_entry.get(mid)
            if (key == "titles" or (key == "recent" and d and d >= recent_limit)
                    or (key == "old" and d and d < old_limit) or (key == "never" and mid not in last_broadcast)
                    or (key == "to_check" and mid in media_with_issues)):
                out.add(mid)
        return out
    for e in entries:
        if e.category_id != cid:
            continue
        d = e.entered
        if (key == "titles" or (key == "recent" and d and d >= recent_limit)
                or (key == "old" and d and d < old_limit) or (key == "never" and e.media_id not in last_broadcast)
                or (key == "to_check" and e.media_id in media_with_issues)):
            out.add(e.media_id)
    return out
