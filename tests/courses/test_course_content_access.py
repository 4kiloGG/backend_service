"""Tests for Q-c: course recordings, resources, comments, reactions, and curriculum require enrollment."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import security.authz as authz
from main import app

NOW = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)
STAMP = NOW.isoformat()
RELEASED = (NOW - timedelta(days=2)).isoformat()


@pytest.fixture
def course_db(fake_db, clock, monkeypatch):
    clock.set(NOW)
    db = fake_db(
        "security.authz",
        "core.supabase.client",
        "services.courses",
        "services.utils",
        "services.course_curriculum.reader",
        "services.course_curriculum.resources",
        "services.reactions",
        tables={
            "students": [
                {"id": "s-admin", "user_id": "u-admin", "role": "admin", "account_verified": "active"},
                {"id": "s-mgr", "user_id": "u-mgr", "role": "course_manager", "account_verified": "active"},
                {"id": "s-enr", "user_id": "u-enr", "role": "student", "account_verified": "active", "batch_year": 2017, "first_name": "Abebe", "last_name": "Kebede"},
                {"id": "s-mod-enr", "user_id": "u-mod-enr", "role": "qr-moderator", "account_verified": "active", "batch_year": 2017},
                {"id": "s-mod", "user_id": "u-mod", "role": "qr-moderator", "account_verified": "active", "batch_year": 2017},
                {"id": "s-unenr", "user_id": "u-unenr", "role": "student", "account_verified": "active", "batch_year": 2017},
                {"id": "s-grad-enr", "user_id": "u-grad-enr", "role": "student", "account_verified": "graduated", "batch_year": 2014},
                {"id": "s-grad-unenr", "user_id": "u-grad-unenr", "role": "student", "account_verified": "graduated", "batch_year": 2014},
            ],
            "courses": [
                {"id": "c-1", "code": "CRS-1", "title": "Doctrine", "status": "active", "created_at": STAMP},
            ],
            "course_enrollments": [
                {"id": "en-1", "course_id": "c-1", "run_id": "r-1", "student_id": "s-enr"},
                {"id": "en-3", "course_id": "c-1", "run_id": "r-1", "student_id": "s-mod-enr"},
                {"id": "en-2", "course_id": "c-1", "run_id": "r-1", "student_id": "s-grad-enr"},
            ],
            "course_recordings": [
                {
                    "id": "rec-1",
                    "course_id": "c-1",
                    "title": "Session 1 Recording",
                    "session_date": "2026-12-20",
                    "audio_url": "https://cdn.example.com/s1.mp3",
                    "cover_image_url": None,
                    "duration_sec": 1200,
                    "created_at": STAMP,
                }
            ],
            "recording_comments": [
                {
                    "id": "cmt-1",
                    "recording_id": "rec-1",
                    "student_id": "s-enr",
                    "body": "Great lesson",
                    "sentiment": "positive",
                    "created_at": STAMP,
                    "parent_id": None,
                }
            ],
            "reactions": [],
            "course_offerings": [
                {
                    "id": "off-1",
                    "course_id": "c-1",
                    "run_id": "r-1",
                    "label": "Morning",
                    "cohort": None,
                    "meeting_day": "saturday",
                    "meeting_time": time(9, 0).isoformat(),
                    "timezone": "UTC",
                    "attendance_window_minutes": 30,
                    "release_offset_minutes": 0,
                    "created_at": STAMP,
                    "updated_at": STAMP,
                }
            ],
            "course_weeks": [
                {
                    "id": "wk-1",
                    "offering_id": "off-1",
                    "week_number": 1,
                    "title": "Week 1",
                    "notes": None,
                    "is_published": True,
                    "released_at": RELEASED,
                    "created_at": STAMP,
                }
            ],
            "course_chapters": [
                {
                    "id": "ch-1",
                    "course_id": "c-1",
                    "sequence": 1,
                    "title": "Intro",
                    "description": None,
                    "learning_objectives": [],
                    "created_at": STAMP,
                }
            ],
            "course_chapter_sessions": [
                {
                    "id": "sess-1",
                    "chapter_id": "ch-1",
                    "week_id": "wk-1",
                    "sequence_in_week": 1,
                    "continuation_of": None,
                    "session_title": "Opening",
                    "session_overview": None,
                    "is_final_segment": False,
                    "created_at": STAMP,
                }
            ],
            "course_session_blocks": [
                {
                    "id": "blk-1",
                    "session_id": "sess-1",
                    "block_type": "notes",
                    "heading": "Lecture",
                    "content": {"body": "Notes"},
                    "sequence": 1,
                    "created_at": STAMP,
                }
            ],
            "course_session_resources": [
                {
                    "id": "res-1",
                    "block_id": "blk-1",
                    "resource_type": "pdf",
                    "title": "Handout",
                    "description": "Week 1 PDF",
                    "url": "https://cdn.example.com/w1.pdf",
                    "storage_path": None,
                    "metadata": {},
                    "created_at": STAMP,
                }
            ],
            "course_week_quizzes": [],
            "course_week_quiz_questions": [],
        },
    )
    monkeypatch.setattr(authz, "extract_user_id", lambda token: token.removeprefix("tok-"))
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db
    authz._CACHE.clear()


def _req(method: str, path: str, user_id: str, **kwargs):
    client = TestClient(app)
    return client.request(method, path, headers={"Authorization": f"Bearer tok-{user_id}"}, **kwargs)


READ_PATHS = [
    "/courses/c-1/recordings",
    "/courses/recordings/rec-1",
    "/courses/recordings/rec-1/comments",
    "/courses/recordings/comments/cmt-1/reactions",
    "/courses/c-1/resources",
    "/courses/resources/res-1",
    "/courses/offerings/off-1/curriculum",
    "/courses/offerings/off-1/sessions/current",
    "/courses/weeks/wk-1/curriculum",
]


@pytest.mark.parametrize("user_id", ["u-enr", "u-mod-enr", "u-admin", "u-mgr"])
def test_enrolled_student_and_staff_can_read_all_course_content(course_db, user_id):
    for path in READ_PATHS:
        resp = _req("GET", path, user_id)
        assert resp.status_code == 200, f"{user_id} GET {path}: {resp.status_code} {resp.text}"


def test_enrolled_student_can_post_comment_and_react(course_db):
    cmt = _req(
        "POST",
        "/courses/recordings/rec-1/comments",
        "u-enr",
        json={"body": "Amen!", "sentiment": "insight"},
    )
    assert cmt.status_code == 200, cmt.text

    react = _req(
        "PUT",
        "/courses/recordings/comments/cmt-1/reactions",
        "u-enr",
        json={"reaction": "like"},
    )
    assert react.status_code == 200, react.text


@pytest.mark.parametrize("user_id", ["u-unenr", "u-mod"])
@pytest.mark.parametrize("path", READ_PATHS)
def test_unenrolled_student_or_moderator_gets_403_not_registered(course_db, path, user_id):
    resp = _req("GET", path, user_id)
    assert resp.status_code == 403, f"GET {path}: {resp.status_code} {resp.text}"
    assert resp.json()["error"]["message"] == "not_registered"


def test_unenrolled_active_student_cannot_comment_or_react(course_db):
    cmt = _req(
        "POST",
        "/courses/recordings/rec-1/comments",
        "u-unenr",
        json={"body": "Should fail", "sentiment": "neutral"},
    )
    assert cmt.status_code == 403
    assert cmt.json()["error"]["message"] == "not_registered"

    react = _req(
        "PUT",
        "/courses/recordings/comments/cmt-1/reactions",
        "u-unenr",
        json={"reaction": "like"},
    )
    assert react.status_code == 403
    assert react.json()["error"]["message"] == "not_registered"

    unreact = _req("DELETE", "/courses/recordings/comments/cmt-1/reactions", "u-unenr")
    assert unreact.status_code == 403
    assert unreact.json()["error"]["message"] == "not_registered"


def test_graduated_student_read_only_respects_enrollment(course_db):
    for path in READ_PATHS:
        enr = _req("GET", path, "u-grad-enr")
        assert enr.status_code == 200, f"grad enrolled GET {path}: {enr.status_code} {enr.text}"
        unenr = _req("GET", path, "u-grad-unenr")
        assert unenr.status_code == 403, f"grad unenrolled GET {path}: {unenr.status_code}"
        assert unenr.json()["error"]["message"] == "not_registered"

    # Enrolled graduated student stays read-only on mutations
    cmt = _req(
        "POST",
        "/courses/recordings/rec-1/comments",
        "u-grad-enr",
        json={"body": "Read-only test", "sentiment": "neutral"},
    )
    assert cmt.status_code == 403
    assert cmt.json()["error"]["message"] == "account_graduated"


def test_paging_recording_comments_shows_every_comment_once(course_db, login):
    # Two share a timestamp, so the page boundary has to tell them apart.
    course_db.tables["recording_comments"] = [
        {"id": f"k{i}", "recording_id": "rec-1", "student_id": "s-enr", "body": f"c{i}", "sentiment": "neutral",
         "created_at": (NOW + timedelta(minutes=min(i, 3))).isoformat(), "parent_id": None}
        for i in range(5)
    ]
    student = login("student", "u-enr")
    seen, cursor = [], None
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = student.get("/courses/recordings/rec-1/comments", params=params).json()
        seen += [c["id"] for c in page["comments"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert sorted(seen) == ["k0", "k1", "k2", "k3", "k4"]


def test_recording_comments_include_author_name(course_db, login):
    course_db.tables["recording_comments"].append({
        "id": "cmt-admin",
        "recording_id": "rec-1",
        "student_id": "s-admin",
        "body": "Admin note",
        "sentiment": "neutral",
        "created_at": (NOW + timedelta(minutes=1)).isoformat(),
        "parent_id": None,
    })
    student = login("student", "u-enr")

    listed = student.get("/courses/recordings/rec-1/comments")
    assert listed.status_code == 200
    by_id = {c["id"]: c for c in listed.json()["comments"]}
    assert by_id["cmt-1"]["author_name"] == "Abebe Kebede"
    assert by_id["cmt-admin"]["author_name"] is None

    created = student.post(
        "/courses/recordings/rec-1/comments",
        json={"body": "Follow-up", "sentiment": "neutral"},
    )
    assert created.status_code == 200
    assert created.json()["comment"]["author_name"] == "Abebe Kebede"
