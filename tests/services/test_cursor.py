import base64
import re
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException

from services import announcements, blog, events, forum
from utils.cursor import apply_cursor, decode_cursor, encode_cursor

CURSOR_RE = re.compile(
    r"^([a-z_]+)\.(lt|gt)\.(.+),and\(([a-z_]+)\.eq\.(.+),([a-z_]+)\.(lt|gt)\.(.+)\)$"
)


class FakeQuery:
    def __init__(self, rows):
        self.rows = list(rows)
        self.filters = []
        self.orders = []
        self.max_rows = None

    def select(self, *_args):
        return self

    def is_(self, col, value):
        if value is None:
            self.filters.append(lambda r: r.get(col) is None)
        else:
            self.filters.append(lambda r: r.get(col) == value)
        return self

    def eq(self, col, value):
        self.filters.append(lambda r: r.get(col) == value)
        return self

    def gte(self, col, value):
        self.filters.append(lambda r: r.get(col) is not None and r[col] >= value)
        return self

    def lt(self, col, value):
        self.filters.append(lambda r: r.get(col) is not None and r[col] < value)
        return self

    def contains(self, col, values):
        self.filters.append(lambda r: all(v in (r.get(col) or []) for v in values))
        return self

    def in_(self, col, values):
        allowed = set(values)
        self.filters.append(lambda r: r.get(col) in allowed)
        return self

    def or_(self, expr):
        match = CURSOR_RE.match(expr)
        assert match, f"unexpected or_ expression: {expr}"
        col, op, val, col2, eq_val, col3, op2, val2 = match.groups()

        def matches(row):
            def compare(c, o, v):
                current = row.get(c)
                if current is None:
                    return False
                return current < v if o == "lt" else current > v

            return compare(col, op, val) or (
                row.get(col2) == eq_val and compare(col3, op2, val2)
            )

        self.filters.append(matches)
        return self

    def order(self, col, desc=False):
        self.orders.append((col, desc))
        return self

    def limit(self, n):
        self.max_rows = n
        return self

    def range(self, start, end):
        assert start == 0, "these tests have less than one page"
        return self.limit(end + 1)

    def execute(self):
        rows = [r for r in self.rows if all(f(r) for f in self.filters)]
        for col, desc in reversed(self.orders):
            rows.sort(key=lambda r: r[col], reverse=desc)
        if self.max_rows is not None:
            rows = rows[: self.max_rows]
        return type("Resp", (), {"data": rows})()


class FakeSupabase:
    def __init__(self, tables):
        self.tables = tables

    def table(self, name):
        return FakeQuery(self.tables.get(name, []))


def _wire(monkeypatch, module, tables):
    monkeypatch.setattr(module, "get_supabase_client", lambda: FakeSupabase(tables))


SAME_TS = "2025-12-13T10:00:00+00:00"
IDS = [
    "00000000-0000-0000-0000-000000000001",
    "00000000-0000-0000-0000-000000000002",
    "00000000-0000-0000-0000-000000000003",
]


def _ids():
    return IDS


def test_encode_decode_roundtrip():
    cursor = encode_cursor(SAME_TS, IDS[0])
    assert decode_cursor(cursor) == (SAME_TS, IDS[0])


@pytest.mark.parametrize(
    "cursor",
    [
        "not-base64!!",
        base64.urlsafe_b64encode(b"no-separator").decode(),
        base64.urlsafe_b64encode(b"not-a-timestamp|" + IDS[0].encode()).decode(),
        base64.urlsafe_b64encode(SAME_TS.encode() + b"|not-a-uuid").decode(),
        # Attempt to inject extra PostgREST filter syntax via the id half.
        base64.urlsafe_b64encode(
            SAME_TS.encode() + b"|0),or(id.neq.0"
        ).decode(),
    ],
)
def test_decode_cursor_rejects_invalid_values(cursor):
    with pytest.raises(HTTPException) as exc:
        decode_cursor(cursor)
    assert exc.value.status_code == 400
    assert exc.value.detail == "invalid cursor"


def test_apply_cursor_direction():
    captured = {}

    class Q:
        def or_(self, expr):
            captured["expr"] = expr
            return self

    apply_cursor(Q(), "created_at", "id", SAME_TS, IDS[0])
    assert captured["expr"] == f"created_at.lt.{SAME_TS},and(created_at.eq.{SAME_TS},id.lt.{IDS[0]})"

    apply_cursor(Q(), "starts_at", "id", SAME_TS, IDS[0], descending=False)
    assert captured["expr"] == f"starts_at.gt.{SAME_TS},and(starts_at.eq.{SAME_TS},id.gt.{IDS[0]})"


def _exhaust(fetch):
    seen = []
    cursor = None
    while True:
        page, cursor = fetch(cursor)
        seen.extend(page)
        if cursor is None:
            return seen


def test_announcements_tiebreak_pages_yield_each_row_once(monkeypatch):
    rows = [
        {"id": i, "title": f"t{n}", "tags": ["news"], "created_at": SAME_TS}
        for n, i in enumerate(IDS)
    ]
    _wire(monkeypatch, announcements, {"announcements": rows})

    seen = _exhaust(
        lambda cursor: (
            lambda resp: ([i.id for i in resp.items], resp.next_cursor)
        )(announcements.list_announcements(limit=1, cursor=cursor))
    )

    assert seen == list(reversed(IDS))


def test_blog_posts_tiebreak_respects_published_filter(monkeypatch):
    rows = [
        {
            "id": i,
            "slug": f"post-{n}",
            "title": "t",
            "body_markdown": "b",
            "status": "published",
            "author_user_id": "u1",
            "created_at": SAME_TS,
            "updated_at": SAME_TS,
            "deleted_at": None,
        }
        for n, i in enumerate(IDS)
    ]
    rows.append(
        {
            **rows[0],
            "id": "00000000-0000-0000-0000-000000000009",
            "status": "draft",
        }
    )
    _wire(monkeypatch, blog, {"blog_posts": rows})

    seen = _exhaust(
        lambda cursor: (
            lambda resp: ([i.id for i in resp.items], resp.next_cursor)
        )(blog.list_blog_posts(limit=1, cursor=cursor))
    )

    assert seen == list(reversed(IDS))


def test_forum_posts_tiebreak_respects_category_filter(monkeypatch):
    rows = [
        {
            "id": i,
            "title": "t",
            "body_markdown": "b",
            "category": "help",
            "images": [],
            "tags": [],
            "author_user_id": "u1",
            "locked": False,
            "created_at": SAME_TS,
            "updated_at": SAME_TS,
            "deleted_at": None,
        }
        for i in IDS
    ]
    rows.append({**rows[0], "id": "00000000-0000-0000-0000-000000000009", "category": "general"})
    _wire(monkeypatch, forum, {"forum_posts": rows})

    seen = _exhaust(
        lambda cursor: (
            lambda resp: ([i.id for i in resp.items], resp.next_cursor)
        )(forum.list_forum_posts(limit=1, cursor=cursor, category="help"))
    )

    assert seen == list(reversed(IDS))


def test_forum_comments_tiebreak_pages_yield_each_row_once(monkeypatch):
    post_id = "11111111-1111-1111-1111-111111111111"
    rows = [
        {
            "id": i,
            "post_id": post_id,
            "parent_id": None,
            "depth": 0,
            "body_markdown": "b",
            "author_user_id": "u1",
            "created_at": SAME_TS,
            "updated_at": SAME_TS,
            "deleted_at": None,
        }
        for i in IDS
    ]
    _wire(monkeypatch, forum, {"forum_comments": rows})

    seen = _exhaust(
        lambda cursor: (
            lambda resp: ([c.id for c in resp.comments], resp.next_cursor)
        )(forum.list_forum_comments(post_id=post_id, limit=1, cursor=cursor))
    )

    assert sorted(seen) == sorted(IDS)
    assert len(seen) == len(set(seen)) == 3


def test_events_tiebreak_pages_ascending(monkeypatch):
    starts_at = (datetime.utcnow() + timedelta(days=1)).isoformat()
    rows = [
        {
            "id": i,
            "title": "e",
            "description": None,
            "starts_at": starts_at,
            "ends_at": (datetime.fromisoformat(starts_at) + timedelta(hours=2)).isoformat(),
            "location": None,
            "created_at": starts_at,
            "updated_at": starts_at,
        }
        for i in IDS
    ]
    _wire(monkeypatch, events, {"events": rows})

    seen = _exhaust(
        lambda cursor: (
            lambda resp: ([e["id"] for e in resp["items"]], resp["next_cursor"])
        )(events.list_upcoming_events(days=30, limit=1, cursor=cursor))
    )

    assert seen == IDS
