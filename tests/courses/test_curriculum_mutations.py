from __future__ import annotations

from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from typing import Any, Dict, Iterable, List

import pytest
from fastapi import HTTPException

import services.course_curriculum.writer as writer_module
from schemas.course_curriculum import (
    ChapterSessionUpdateRequest,
    SessionBlockUpdateRequest,
    SessionResourceUpdateRequest,
)


NOW = datetime(2025, 11, 6, 12, 0, tzinfo=timezone.utc)
SESSION_ONE_ID = "session-001"
SESSION_TWO_ID = "session-002"
BLOCK_ONE_ID = "block-001"
BLOCK_TWO_ID = "block-002"
RESOURCE_ONE_ID = "resource-001"
RESOURCE_TWO_ID = "resource-002"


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
        self._insert_rows: list[Dict[str, Any]] = []
        self._update_data: Dict[str, Any] | None = None

    def select(self, columns: str):
        self._operation = "select"
        self._selected_columns = columns
        return self

    def insert(self, data: Dict[str, Any] | Iterable[Dict[str, Any]]):
        self._operation = "insert"
        if isinstance(data, dict):
            self._insert_rows = [data]
        else:
            self._insert_rows = list(data)
        return self

    def update(self, data: Dict[str, Any]):
        self._operation = "update"
        self._update_data = dict(data)
        return self

    def delete(self):
        self._operation = "delete"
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
        table_rows = self._tables.setdefault(self._table_name, [])
        if self._operation == "insert":
            inserted: list[Dict[str, Any]] = []
            for row in self._insert_rows:
                row_copy = dict(row)
                table_rows.append(row_copy)
                inserted.append(dict(row_copy))
            return SimpleNamespace(data=inserted, error=None)

        if self._operation == "update":
            if self._update_data is None:
                return SimpleNamespace(data=[], error=None)
            rows = list(self._matching_rows(table_rows))
            for row in rows:
                row.update(self._update_data)
            updated = [dict(row) for row in rows]
            return SimpleNamespace(data=updated, error=None)

        if self._operation == "delete":
            rows = list(self._matching_rows(table_rows))
            for row in rows:
                table_rows.remove(row)
                if self._table_name == "course_session_blocks":
                    resources = self._tables.get("course_session_resources", [])
                    self._tables["course_session_resources"] = [
                        r for r in resources if r.get("block_id") != row.get("id")
                    ]
                if self._table_name == "course_chapter_sessions":
                    blocks = self._tables.get("course_session_blocks", [])
                    for block in list(blocks):
                        if block.get("session_id") == row.get("id"):
                            blocks.remove(block)
                            resources = self._tables.get("course_session_resources", [])
                            self._tables["course_session_resources"] = [
                                r for r in resources if r.get("block_id") != block.get("id")
                            ]
            return SimpleNamespace(data=None, error=None)

        rows = list(self._matching_rows(table_rows))
        rows = self._apply_order(rows)
        projected = [self._project(row) for row in rows]
        if self._want_single:
            data = projected[0] if projected else None
        else:
            data = projected
        return SimpleNamespace(data=data, error=None)

    def _matching_rows(self, rows: List[Dict[str, Any]]):
        result = rows
        for column, value in self._filters:
            result = [row for row in result if row.get(column) == value]
        for column, allowed in self._in_filters:
            result = [row for row in result if row.get(column) in allowed]
        return result

    def _apply_order(self, rows: List[Dict[str, Any]]):
        ordered = list(rows)
        for column, desc in reversed(self._orderings):
            ordered.sort(key=lambda row: row.get(column), reverse=desc)
        return ordered

    def _project(self, row: Dict[str, Any]):
        if not self._selected_columns or self._selected_columns.strip() in {"", "*"}:
            return dict(row)
        columns = [col.strip() for col in self._selected_columns.replace("\n", "").split(",") if col.strip()]
        return {col: row.get(col) for col in columns}


class FakeSupabaseClient:
    def __init__(self, tables: Dict[str, List[Dict[str, Any]]]):
        self._tables = tables

    def table(self, name: str):
        return FakeQuery(self._tables, name)


def _build_tables() -> Dict[str, List[Dict[str, Any]]]:
    created_one = NOW - timedelta(days=10)
    created_two = NOW - timedelta(days=9)
    return {
        "course_chapter_sessions": [
            {
                "id": SESSION_ONE_ID,
                "chapter_id": "chapter-001",
                "week_id": "week-001",
                "sequence_in_week": 1,
                "continuation_of": None,
                "session_title": "Introductions",
                "session_overview": "Overview",
                "is_final_segment": False,
                "created_at": created_one,
            },
            {
                "id": SESSION_TWO_ID,
                "chapter_id": "chapter-002",
                "week_id": "week-002",
                "sequence_in_week": 2,
                "continuation_of": SESSION_ONE_ID,
                "session_title": "Planning",
                "session_overview": "",
                "is_final_segment": True,
                "created_at": created_two,
            },
        ],
        "course_session_blocks": [
            {
                "id": BLOCK_ONE_ID,
                "session_id": SESSION_ONE_ID,
                "block_type": "summary",
                "heading": "Kickoff",
                "content": {"text": "Welcome"},
                "sequence": 1,
                "created_at": created_one,
            },
            {
                "id": BLOCK_TWO_ID,
                "session_id": SESSION_TWO_ID,
                "block_type": "notes",
                "heading": "Plan",
                "content": {"text": "Plan"},
                "sequence": 1,
                "created_at": created_two,
            },
        ],
        "course_session_resources": [
            {
                "id": RESOURCE_ONE_ID,
                "block_id": BLOCK_ONE_ID,
                "resource_type": "link",
                "title": "Agenda",
                "description": "",
                "url": "https://example.com/agenda",
                "storage_path": None,
                "metadata": {"version": 1},
                "created_at": created_one,
            },
            {
                "id": RESOURCE_TWO_ID,
                "block_id": BLOCK_TWO_ID,
                "resource_type": "pdf",
                "title": "Plan Document",
                "description": "",
                "url": None,
                "storage_path": "documents/plan.pdf",
                "metadata": {},
                "created_at": created_two,
            },
        ],
    }


@pytest.fixture
def fake_supabase(monkeypatch):
    tables = _build_tables()
    client = FakeSupabaseClient(tables)
    original = writer_module.get_supabase_client
    monkeypatch.setattr(writer_module, "get_supabase_client", lambda: client)
    try:
        yield tables
    finally:
        writer_module.get_supabase_client = original


def test_update_chapter_session_persists_changes(fake_supabase):
    payload = ChapterSessionUpdateRequest(session_title="New Title", sequence_in_week=3)
    updated = writer_module.update_chapter_session(SESSION_ONE_ID, payload)
    assert updated.session_title == "New Title"
    assert updated.sequence_in_week == 3
    row = next(row for row in fake_supabase["course_chapter_sessions"] if row["id"] == SESSION_ONE_ID)
    assert row["session_title"] == "New Title"
    assert row["sequence_in_week"] == 3


def test_update_chapter_session_no_fields_returns_current(fake_supabase):
    original_title = next(row for row in fake_supabase["course_chapter_sessions"] if row["id"] == SESSION_TWO_ID)["session_title"]
    updated = writer_module.update_chapter_session(SESSION_TWO_ID, ChapterSessionUpdateRequest())
    assert updated.session_title == original_title


def test_delete_chapter_session_removes_blocks_and_resources(fake_supabase):
    writer_module.delete_chapter_session(SESSION_ONE_ID)
    assert all(row["id"] != SESSION_ONE_ID for row in fake_supabase["course_chapter_sessions"])
    assert all(block["session_id"] != SESSION_ONE_ID for block in fake_supabase["course_session_blocks"])
    assert all(res["block_id"] != BLOCK_ONE_ID for res in fake_supabase["course_session_resources"])


def test_update_session_block_normalizes_content(fake_supabase):
    payload = SessionBlockUpdateRequest(heading="Updated", content=None)
    updated = writer_module.update_session_block(BLOCK_ONE_ID, payload)
    assert updated.heading == "Updated"
    assert updated.content == {}
    row = next(row for row in fake_supabase["course_session_blocks"] if row["id"] == BLOCK_ONE_ID)
    assert row["content"] == {}


def test_delete_session_block_removes_resources(fake_supabase):
    writer_module.delete_session_block(BLOCK_TWO_ID)
    assert all(block["id"] != BLOCK_TWO_ID for block in fake_supabase["course_session_blocks"])
    assert all(res["block_id"] != BLOCK_TWO_ID for res in fake_supabase["course_session_resources"])


def test_update_session_resource_updates_metadata(fake_supabase):
    payload = SessionResourceUpdateRequest(title="Updated Agenda", metadata={"version": 2})
    updated = writer_module.update_session_resource(RESOURCE_ONE_ID, payload)
    assert updated.title == "Updated Agenda"
    assert updated.metadata == {"version": 2}
    row = next(row for row in fake_supabase["course_session_resources"] if row["id"] == RESOURCE_ONE_ID)
    assert row["metadata"] == {"version": 2}


def test_update_session_resource_requires_target(fake_supabase):
    payload = SessionResourceUpdateRequest(url=None, storage_path=None)
    with pytest.raises(HTTPException) as exc:
        writer_module.update_session_resource(RESOURCE_ONE_ID, payload)
    assert exc.value.status_code == 400
    assert exc.value.detail == "resource_target_required"


def test_delete_session_resource_removes_row(fake_supabase):
    writer_module.delete_session_resource(RESOURCE_TWO_ID)
    assert all(res["id"] != RESOURCE_TWO_ID for res in fake_supabase["course_session_resources"])
