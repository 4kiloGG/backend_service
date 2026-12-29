from __future__ import annotations

from datetime import datetime, timedelta, timezone, time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from main import app
import services.course_curriculum.reader as reader_module
from security.authz import get_current_user, UserContext


OFFERING_ID = "offering-001"
RELEASED_WEEK_ID = "week-001"
SCHEDULED_WEEK_ID = "week-002"
UNPUBLISHED_WEEK_ID = "week-003"
CHAPTER_ONE_ID = "chapter-001"
CHAPTER_TWO_ID = "chapter-002"
SESSION_ONE_ID = "session-001"
SESSION_TWO_ID = "session-002"

NOW = datetime.now(timezone.utc)


class FakeQuery:
    def __init__(self, rows):
        self._rows = rows
        self._selected_columns: str | None = None
        self._filters: list[tuple[str, object]] = []
        self._in_filters: list[tuple[str, set[str]]] = []
        self._orderings: list[tuple[str, bool]] = []
        self._want_single = False
        self._limit: int | None = None

    def select(self, columns: str):
        self._selected_columns = columns
        return self

    def eq(self, column: str, value):
        self._filters.append((column, value))
        return self

    def in_(self, column: str, values):
        self._in_filters.append((column, set(values)))
        return self

    def order(self, column: str, desc: bool = False):
        self._orderings.append((column, bool(desc)))
        return self

    def single(self):
        self._want_single = True
        return self

    def limit(self, count: int):
        self._limit = count
        return self

    def execute(self):
        rows = list(self._rows)
        for column, value in self._filters:
            rows = [row for row in rows if row.get(column) == value]
        for column, allowed in self._in_filters:
            rows = [row for row in rows if row.get(column) in allowed]
        for column, desc in reversed(self._orderings):
            rows = sorted(rows, key=lambda row: row.get(column), reverse=desc)
        if self._limit is not None:
            rows = rows[: self._limit]
        if self._selected_columns and self._selected_columns.strip() not in {"", "*"}:
            cols = [col.strip() for col in self._selected_columns.replace("\n", "").split(",") if col.strip()]
            rows = [{col: row.get(col) for col in cols} for row in rows]
        data = rows[0] if self._want_single else rows
        return SimpleNamespace(data=data, error=None)


class FakeSupabaseClient:
    def __init__(self, tables: dict[str, list[dict[str, object]]]):
        self._tables = tables

    def table(self, name: str):
        rows = self._tables.get(name, [])
        return FakeQuery(rows)


def build_fake_tables() -> dict[str, list[dict[str, object]]]:
    return {
        "students": [{"id": "student-123", "user_id": "user-123"}],
        "course_enrollments": [
            {"id": "enr-1", "course_id": "course-001", "student_id": "student-123"}
        ],
        "course_offerings": [
            {
                "id": OFFERING_ID,
                "course_id": "course-001",
                "label": "Fall 2025",
                "cohort": "fall",
                "meeting_day": "saturday",
                "meeting_time": time(9, 0),
                "timezone": "UTC",
                "attendance_window_minutes": 15,
                "release_offset_minutes": 0,
                "created_at": NOW - timedelta(days=45),
                "updated_at": NOW - timedelta(days=1),
            }
        ],
        "course_weeks": [
            {
                "id": RELEASED_WEEK_ID,
                "offering_id": OFFERING_ID,
                "week_number": 1,
                "title": "Week 1",
                "notes": "Introductions",
                "is_published": True,
                "released_at": NOW - timedelta(days=3),
                "created_at": NOW - timedelta(days=40),
            },
            {
                "id": SCHEDULED_WEEK_ID,
                "offering_id": OFFERING_ID,
                "week_number": 2,
                "title": "Week 2",
                "notes": "Deep dive",
                "is_published": True,
                "released_at": NOW + timedelta(days=2),
                "created_at": NOW - timedelta(days=33),
            },
            {
                "id": UNPUBLISHED_WEEK_ID,
                "offering_id": OFFERING_ID,
                "week_number": 3,
                "title": "Week 3",
                "notes": "Project work",
                "is_published": False,
                "released_at": None,
                "created_at": NOW - timedelta(days=26),
            },
        ],
        "course_chapter_sessions": [
            {
                "id": SESSION_ONE_ID,
                "chapter_id": CHAPTER_ONE_ID,
                "week_id": RELEASED_WEEK_ID,
                "sequence_in_week": 1,
                "continuation_of": None,
                "session_title": "Kickoff",
                "session_overview": "Overview",
                "is_final_segment": False,
                "created_at": NOW - timedelta(days=39),
            },
            {
                "id": SESSION_TWO_ID,
                "chapter_id": CHAPTER_TWO_ID,
                "week_id": SCHEDULED_WEEK_ID,
                "sequence_in_week": 1,
                "continuation_of": None,
                "session_title": "Planning",
                "session_overview": "",
                "is_final_segment": False,
                "created_at": NOW - timedelta(days=32),
            },
        ],
        "course_chapters": [
            {
                "id": CHAPTER_ONE_ID,
                "course_id": "course-001",
                "sequence": 1,
                "title": "Foundations",
                "description": "",
                "learning_objectives": ["Understand goals"],
                "created_at": NOW - timedelta(days=60),
            },
            {
                "id": CHAPTER_TWO_ID,
                "course_id": "course-001",
                "sequence": 2,
                "title": "Details",
                "description": None,
                "learning_objectives": ["Plan curriculum"],
                "created_at": NOW - timedelta(days=59),
            },
        ],
        "course_session_blocks": [],
        "course_session_resources": [],
        "course_week_quizzes": [
            {
                "id": "quiz-001",
                "week_id": RELEASED_WEEK_ID,
                "title": "Week 1 Quiz",
                "description": "Basics",
                "passing_score": 1,
                "time_limit_minutes": 10,
                "max_attempts": 2,
                "published": True,
                "created_at": NOW - timedelta(days=40),
                "updated_at": NOW - timedelta(days=30),
            }
        ],
        "course_week_quiz_questions": [
            {
                "id": "quiz-question-001",
                "quiz_id": "quiz-001",
                "question_type": "multiple_choice",
                "prompt": "What is 2+2?",
                "options": ["3", "4"],
                "answer_key": "4",
                "points": 2,
                "sequence": 1,
                "created_at": NOW - timedelta(days=39),
                "updated_at": NOW - timedelta(days=35),
            }
        ],
    }


def set_user_role(role: str):
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="user-123", role=role)


def clear_user_override():
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture(autouse=True)
def reset_supabase_patch():
    # Ensure we start each test with a clean patch
    original = reader_module.get_supabase_client
    yield
    reader_module.get_supabase_client = original


def test_student_curriculum_hides_unreleased_weeks():
    tables = build_fake_tables()
    reader_module.get_supabase_client = lambda: FakeSupabaseClient(tables)
    set_user_role("student")
    client = TestClient(app)
    try:
        response = client.get(f"/courses/offerings/{OFFERING_ID}/curriculum")
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["offering"]["total_weeks"] == 3
        assert payload["offering"]["upcoming_week_number"] == 2
        weeks = payload["weeks"]
        assert len(weeks) == 1
        assert weeks[0]["week"]["id"] == RELEASED_WEEK_ID
        assert weeks[0]["sessions"] and weeks[0]["sessions"][0]["session"]["id"] == SESSION_ONE_ID
    finally:
        clear_user_override()


def test_admin_curriculum_sees_all_weeks():
    tables = build_fake_tables()
    reader_module.get_supabase_client = lambda: FakeSupabaseClient(tables)
    set_user_role("admin")
    client = TestClient(app)
    try:
        response = client.get(f"/courses/offerings/{OFFERING_ID}/curriculum")
        assert response.status_code == 200, response.text
        payload = response.json()
        weeks = [week["week"]["week_number"] for week in payload["weeks"]]
        assert weeks == [1, 2, 3]
        assert payload["offering"]["upcoming_week_number"] == 2
    finally:
        clear_user_override()


def test_curriculum_includes_quiz_summary():
    tables = build_fake_tables()
    reader_module.get_supabase_client = lambda: FakeSupabaseClient(tables)
    set_user_role("student")
    client = TestClient(app)
    try:
        response = client.get(f"/courses/offerings/{OFFERING_ID}/curriculum")
        assert response.status_code == 200, response.text
        payload = response.json()
        first_week = payload["weeks"][0]
        quiz_summary = first_week.get("quiz_summary")
        assert quiz_summary is not None
        assert quiz_summary["quiz"]["id"] == "quiz-001"
        assert quiz_summary["question_count"] == 1
        assert quiz_summary["max_score"] == 2
    finally:
        clear_user_override()


def test_student_cannot_fetch_unreleased_week_detail():
    tables = build_fake_tables()
    reader_module.get_supabase_client = lambda: FakeSupabaseClient(tables)
    set_user_role("student")
    client = TestClient(app)
    try:
        response = client.get(f"/courses/weeks/{SCHEDULED_WEEK_ID}/curriculum")
        assert response.status_code == 403
        body = response.json()
        assert body["error"]["message"] == "week_not_released"
    finally:
        clear_user_override()


def test_admin_can_fetch_unreleased_week_detail():
    tables = build_fake_tables()
    reader_module.get_supabase_client = lambda: FakeSupabaseClient(tables)
    set_user_role("admin")
    client = TestClient(app)
    try:
        response = client.get(f"/courses/weeks/{SCHEDULED_WEEK_ID}/curriculum")
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["week"]["id"] == SCHEDULED_WEEK_ID
        assert payload["sessions"][0]["session"]["id"] == SESSION_TWO_ID
    finally:
        clear_user_override()


def test_unregistered_student_cannot_fetch_curriculum():
    tables = build_fake_tables()
    tables["course_enrollments"] = []
    reader_module.get_supabase_client = lambda: FakeSupabaseClient(tables)
    set_user_role("student")
    client = TestClient(app)
    try:
        response = client.get(f"/courses/offerings/{OFFERING_ID}/curriculum")
        assert response.status_code == 403
        assert response.json()["error"]["message"] == "not_registered"
    finally:
        clear_user_override()
