"""The in-memory Supabase behaves like the real client for the calls services use."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from postgrest.exceptions import APIError

from core import clock as clock_module
from tests.fakes.supabase import FakeSupabase

ROWS = [
    {"id": "a", "n": 1, "created_at": "2026-12-01T10:00:00+00:00", "deleted_at": None},
    {"id": "b", "n": 2, "created_at": "2026-12-02T10:00:00+00:00", "deleted_at": None},
    {"id": "c", "n": 3, "created_at": "2026-12-02T10:00:00+00:00", "deleted_at": "2026-12-03T00:00:00+00:00"},
]


@pytest.fixture
def db():
    return FakeSupabase({"t": ROWS})


def ids(resp):
    return [r["id"] for r in resp.data]


@pytest.mark.parametrize(
    "method, value, expected",
    [("gt", 1, ["b", "c"]), ("gte", 2, ["b", "c"]), ("lt", 3, ["a", "b"]), ("lte", 1, ["a"])],
)
def test_number_comparisons(db, method, value, expected):
    assert ids(getattr(db.table("t").select("*"), method)("n", value).execute()) == expected


def test_timestamp_comparison_understands_iso_strings(db):
    resp = db.table("t").select("*").gte("created_at", "2026-12-02T10:00:00Z").execute()
    assert ids(resp) == ["b", "c"]


def test_is_null(db):
    assert ids(db.table("t").select("*").is_("deleted_at", "null").execute()) == ["a", "b"]


def test_or_with_nested_and_like_a_keyset_cursor(db):
    resp = (
        db.table("t")
        .select("*")
        .or_("created_at.lt.2026-12-02T10:00:00+00:00,and(created_at.eq.2026-12-02T10:00:00+00:00,id.lt.c)")
        .order("created_at", desc=True)
        .order("id", desc=True)
        .execute()
    )
    assert ids(resp) == ["b", "a"]


def test_order_on_two_columns(db):
    resp = db.table("t").select("*").order("created_at", desc=True).order("id", desc=True).execute()
    assert ids(resp) == ["c", "b", "a"]


def test_exact_count_ignores_limit(db):
    resp = db.table("t").select("id", count="exact").is_("deleted_at", "null").limit(1).execute()
    assert resp.count == 2
    assert len(resp.data) == 1


def test_single_returns_one_row_or_raises_like_postgrest(db):
    assert db.table("t").select("*").eq("id", "a").single().execute().data["n"] == 1
    with pytest.raises(APIError) as exc:
        db.table("t").select("*").eq("id", "nope").single().execute()
    assert exc.value.code == "PGRST116"


def test_maybe_single_returns_none_when_missing(db):
    assert db.table("t").select("*").eq("id", "nope").maybe_single().execute().data is None


def test_partial_unique_index_only_counts_matching_rows():
    db = FakeSupabase({"m": [{"family": "f1", "student": "s1", "left_at": "2026-01-01"}]})
    db.unique("m", "family", "student", where=lambda r: r.get("left_at") is None)
    db.table("m").insert({"family": "f1", "student": "s1", "left_at": None}).execute()  # rejoin is fine
    with pytest.raises(APIError) as exc:
        db.table("m").insert({"family": "f1", "student": "s1", "left_at": None}).execute()
    assert exc.value.code == "23505"


def test_clock_fixture_freezes_and_moves_time(clock):
    start = clock_module.now()
    assert start == datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
    clock.advance(seconds=30)
    assert clock_module.now() - start == timedelta(seconds=30)


def test_upsert_without_on_conflict_matches_only_the_id():
    db = FakeSupabase({"prefs": [{"id": "p1", "user_id": "u", "kind": "blog", "on": True}]})
    db.unique("prefs", "user_id", "kind")
    with pytest.raises(APIError):
        db.table("prefs").upsert({"user_id": "u", "kind": "blog", "on": False}).execute()


def test_upsert_on_conflict_updates_the_matching_row():
    db = FakeSupabase({"prefs": [{"id": "p1", "user_id": "u", "kind": "blog", "on": True}]})
    db.unique("prefs", "user_id", "kind")
    db.table("prefs").upsert({"user_id": "u", "kind": "blog", "on": False}, on_conflict="user_id,kind").execute()
    db.table("prefs").upsert({"user_id": "u", "kind": "forum", "on": False}, on_conflict="user_id,kind").execute()
    assert [(r["kind"], r["on"]) for r in db.tables["prefs"]] == [("blog", False), ("forum", False)]


def test_not_negates_the_next_filter_only():
    db = FakeSupabase({"t": [{"id": "1", "u": None, "r": "a"}, {"id": "2", "u": "x", "r": "a"}, {"id": "3", "u": "y", "r": "b"}]})
    rows = db.table("t").select("*").not_.is_("u", "null").eq("r", "a").execute().data
    assert [r["id"] for r in rows] == ["2"]
