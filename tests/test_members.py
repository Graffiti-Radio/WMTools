from datetime import datetime, timedelta

from graffiti_biblio import stats
from graffiti_biblio.db import Entry

NOW = datetime(2026, 12, 5)


def test_members_identiques_aux_comptages():
    e = [Entry(1, 10, NOW - timedelta(days=10), "A", "a"), Entry(2, 10, NOW - timedelta(days=2000), "B", "b"),
         Entry(2, 20, NOW - timedelta(days=5), "B", "b"), Entry(3, 20, None, "C", "c")]
    first = {1: NOW - timedelta(days=10), 2: NOW - timedelta(days=2000), 3: None}
    last = {1: NOW}
    issues = {3}
    rows, total = stats.compute(e, {10: "n0", 20: "n+1"}, first, last, issues, now=NOW)
    for r in rows + [total]:
        for key in ("titles", "recent", "old", "never", "to_check"):
            assert len(stats.members(e, first, last, issues, key, r.cid, now=NOW)) == getattr(r, key), (r.name, key)
    assert stats.members(e, first, last, issues, "recent", 20, now=NOW) == {2}
    assert stats.members(e, first, last, issues, "recent", None, now=NOW) == {1}
