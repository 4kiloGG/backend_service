"""GET /courses/quizzes/{quiz_id}/attempts/me: a student's own attempts, newest first."""

from __future__ import annotations

import pytest

import services.course_curriculum.quizzes as quizzes_module
import services.utils as utils_module

QUIZ = "q-1"


def attempt(i, student, number, submitted):
    return {
        "id": f"a-{i}", "quiz_id": QUIZ, "student_id": student, "attempt_number": number,
        "status": "failed" if number == 1 else "passed", "score": 3 + number, "max_score": 10,
        "started_at": submitted, "submitted_at": submitted,
    }


@pytest.fixture
def db(fake_db):
    return fake_db(
        quizzes_module,
        utils_module,
        tables={
            "students": [
                {"id": "s-me", "user_id": "u-me"},
                {"id": "s-other", "user_id": "u-other"},
            ],
            "course_week_quizzes": [{"id": QUIZ, "week_id": "w-1", "published": True}],
            "course_week_quiz_attempts": [
                attempt(1, "s-me", 1, "2026-12-01T10:00:00+00:00"),
                attempt(2, "s-other", 1, "2026-12-02T10:00:00+00:00"),
                attempt(3, "s-me", 2, "2026-12-03T10:00:00+00:00"),
            ],
        },
    )


def test_student_sees_only_their_own_attempts_newest_first(db, login):
    resp = login("student", "u-me").get(f"/courses/quizzes/{QUIZ}/attempts/me")

    assert resp.status_code == 200, resp.text
    attempts = resp.json()["attempts"]
    assert [a["attempt_id"] for a in attempts] == ["a-3", "a-1"]
    assert all(a["student_id"] == "s-me" for a in attempts)
    assert attempts[0]["score"] == 5 and attempts[0]["max_score"] == 10
    assert attempts[0]["submitted_at"].startswith("2026-12-03")


def test_no_attempts_is_an_empty_list(db, login):
    db.tables["students"].append({"id": "s-new", "user_id": "u-new"})

    resp = login("student", "u-new").get(f"/courses/quizzes/{QUIZ}/attempts/me")

    assert resp.status_code == 200
    assert resp.json() == {"attempts": []}


def test_unknown_quiz_is_404(db, login):
    resp = login("student", "u-me").get("/courses/quizzes/nope/attempts/me")

    assert resp.status_code == 404


def test_the_full_attempts_list_stays_staff_only(db, login):
    assert login("student", "u-me").get(f"/courses/quizzes/{QUIZ}/attempts").status_code == 403
