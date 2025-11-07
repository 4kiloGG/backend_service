from __future__ import annotations

from datetime import datetime, timedelta, timezone, time
from types import SimpleNamespace
from typing import Any, Dict, Iterable, List

import pytest

import services.course_curriculum.reader as reader_module


OFFERING_ID = "offering-001"
WEEK_ONE_ID = "week-001"
WEEK_TWO_ID = "week-002"
CHAPTER_ONE_ID = "chapter-001"
SESSION_ONE_ID = "session-001"
SESSION_TWO_ID = "session-002"

RELEASE_ONE = datetime(2025, 10, 30, 8, 0, tzinfo=timezone.utc)
RELEASE_TWO = datetime(2025, 11, 6, 8, 0, tzinfo=timezone.utc)


class FakeQuery:
    def __init__(self, tables: Dict[str, List[Dict[str, Any]]], table_name: str):
        self._tables = tables
        self._table_name = table_name
        self._selected_columns: str | None = None
        self._filters: list[tuple[str, Any]] = []
        self._in_filters: list[tuple[str, set[str]]] = []
        self._orderings: list[tuple[str, bool]] = []
        self._want_single = False
        self._operation = "select"

    def select(self, columns: str):
        self._selected_columns = columns
        return self

    def eq(self, column: str, value: Any):
        self._filters.append((column, value))
        return self

    def in_(self, column: str, values: Iterable[str]):
        self._in_filters.append((column, set(values)))
        return self

    def order(self, column: str, desc: bool = False):
        self._orderings.append((column, bool(desc)))
        return self

    def single(self):
        self._want_single = True
        return self

    def execute(self):
        rows = list(self._tables.get(self._table_name, []))
        for column, value in self._filters:
            rows = [row for row in rows if row.get(column) == value]
        for column, allowed in self._in_filters:
            rows = [row for row in rows if row.get(column) in allowed]
        for column, desc in reversed(self._orderings):
            rows.sort(key=lambda row: row.get(column), reverse=desc)
        if self._selected_columns and self._selected_columns.strip() not in {"", "*"}:
            cols = [col.strip() for col in self._selected_columns.replace("\n", "").split(",") if col.strip()]
            rows = [{col: row.get(col) for col in cols} for row in rows]
        if self._want_single:
            data = rows[0] if rows else None
        else:
            data = rows
        return SimpleNamespace(data=data, error=None)


class FakeSupabaseClient:
    def __init__(self, tables: Dict[str, List[Dict[str, Any]]]):
        self._tables = tables

    def table(self, name: str):
        return FakeQuery(self._tables, name)


def _build_tables() -> Dict[str, List[Dict[str, Any]]]:
    created_base = RELEASE_ONE - timedelta(days=7)
    meeting_time = time(9, 0)
    return {
        "course_offerings": [
            {
                "id": OFFERING_ID,
                "course_id": "course-001",
                "label": "Fall 25",
                "cohort": "fall",
                "meeting_day": "thursday",
                "meeting_time": meeting_time.isoformat(),
                "timezone": "UTC",
                "attendance_window_minutes": 30,
                "release_offset_minutes": 30,
                "created_at": created_base,
                "updated_at": created_base,
            }
        ],
        "course_weeks": [
            {
                "id": WEEK_ONE_ID,
                "offering_id": OFFERING_ID,
                "week_number": 1,
                "title": "Week 1",
                "notes": None,
                "is_published": True,
                "released_at": RELEASE_ONE.isoformat(),
                "created_at": created_base,
            },
            {
                "id": WEEK_TWO_ID,
                "offering_id": OFFERING_ID,
                "week_number": 2,
                "title": "Week 2",
                "notes": None,
                "is_published": True,
                "released_at": RELEASE_TWO.isoformat(),
                "created_at": created_base + timedelta(days=7),
            },
        ],
        "course_chapter_sessions": [
            {
                "id": SESSION_ONE_ID,
                "chapter_id": CHAPTER_ONE_ID,
                "week_id": WEEK_ONE_ID,
                "sequence_in_week": 1,
                "continuation_of": None,
                "session_title": "Kickoff",
                "session_overview": None,
                "is_final_segment": False,
                "created_at": created_base,
            },
            {
                "id": SESSION_TWO_ID,
                "chapter_id": CHAPTER_ONE_ID,
                "week_id": WEEK_TWO_ID,
                "sequence_in_week": 1,
                "continuation_of": SESSION_ONE_ID,
                "session_title": "Planning",
                "session_overview": None,
                "is_final_segment": False,
                "created_at": created_base + timedelta(days=7),
            },
        ],
        "course_chapters": [
            {
                "id": CHAPTER_ONE_ID,
                "course_id": "course-001",
                "sequence": 1,
                "title": "Curriculum",
                "description": None,
                "learning_objectives": None,
                "created_at": created_base - timedelta(days=7),
            }
        ],
        "course_session_blocks": [],
        "course_session_resources": [],
    }


@pytest.fixture(autouse=True)
def patch_supabase(monkeypatch):
    tables = _build_tables()
    client = FakeSupabaseClient(tables)
    monkeypatch.setattr(reader_module, "get_supabase_client", lambda: client)
    yield tables


def test_current_session_window_is_open():
    now = datetime(2025, 11, 6, 9, 15, tzinfo=timezone.utc)
    result = reader_module.get_current_session_window(OFFERING_ID, user_role="student", reference_time=now)
    assert result.window_open is True
    assert result.week is not None
    assert result.week.week.id == WEEK_TWO_ID
    assert result.window_starts_at == datetime(2025, 11, 6, 8, 30, tzinfo=timezone.utc)
    assert result.window_ends_at == datetime(2025, 11, 6, 9, 30, tzinfo=timezone.utc)


def test_current_session_window_prior_to_start_is_closed():
    now = datetime(2025, 11, 6, 8, 0, tzinfo=timezone.utc)
    result = reader_module.get_current_session_window(OFFERING_ID, user_role="student", reference_time=now)
    assert result.window_open is False
    assert result.week is not None
    assert result.week.week.id == WEEK_TWO_ID
    assert result.window_starts_at == datetime(2025, 11, 6, 8, 30, tzinfo=timezone.utc)
