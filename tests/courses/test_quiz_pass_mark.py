"""The quiz pass mark is a percentage of the quiz's points.

Seam 1: HTTP routes, the in-memory database and a signed-in test user.
"""

from __future__ import annotations

import pytest

import services.course_curriculum.quizzes as quizzes_module


@pytest.fixture
def db(fake_db, monkeypatch):
    db = fake_db(quizzes_module, tables={
        "course_offerings": [{"id": "off-1", "course_id": "course-1"}],
        "course_weeks": [{"id": "w-1", "offering_id": "off-1", "is_published": True, "released_at": None}],
        "course_enrollments": [{"id": "e-1", "course_id": "course-1", "student_id": "s-1"}],
        "course_week_quizzes": [], "course_week_quiz_questions": [], "course_week_quiz_attempts": [],
    })
    monkeypatch.setattr(quizzes_module, "get_student_id_by_userid", lambda _uid: "s-1")
    return db


def quiz(db, pass_mark, points):
    db.tables["course_week_quizzes"].append({
        "id": "q-1", "week_id": "w-1", "title": "Week 1", "description": None, "passing_score": pass_mark,
        "time_limit_minutes": None, "max_attempts": 3, "published": True, "created_by": None, "updated_by": None,
        "created_at": "2026-12-01T00:00:00+00:00", "updated_at": "2026-12-01T00:00:00+00:00",
    })
    for n, p in enumerate(points, 1):
        db.tables["course_week_quiz_questions"].append({
            "id": f"qq-{n}", "quiz_id": "q-1", "question_type": "true_false", "prompt": "?", "options": [],
            "answer_key": "true", "points": p, "sequence": n,
            "created_at": "2026-12-01T00:00:00+00:00", "updated_at": "2026-12-01T00:00:00+00:00",
        })


def attempt(login, right, total):
    answers = [{"question_id": f"qq-{n}", "value": "true" if n <= right else "false"} for n in range(1, total + 1)]
    resp = login("student").post("/courses/quizzes/q-1/attempts", json={"responses": answers})
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


@pytest.mark.parametrize("pass_mark, right, passed", [
    (60, 2, False),  # 2 of 5 is 40%
    (60, 3, True),   # exactly 60%
    (61, 3, False),
    (100, 5, True),
    (0, 0, True),    # no pass mark
])
def test_passing_depends_on_the_percentage_scored(db, login, pass_mark, right, passed):
    quiz(db, pass_mark, [1] * 5)
    assert attempt(login, right, 5)["passed"] is passed


def test_a_one_point_quiz_with_a_60_percent_mark_can_be_passed(db, login):
    quiz(db, 60, [1])
    assert attempt(login, 1, 1)["passed"] is True


@pytest.mark.parametrize("bad", [101, -1])
def test_a_pass_mark_outside_0_to_100_is_refused(db, login, bad):
    quiz(db, 50, [1])
    staff = login("course_manager")
    assert staff.patch("/courses/quizzes/q-1", json={"passing_score": bad}).status_code == 422
    assert staff.post("/courses/weeks/w-1/quiz", json={"title": "x", "passing_score": bad}).status_code == 422
    assert db.tables["course_week_quizzes"][0]["passing_score"] == 50


# A published quiz is worth at least one point: with none, 0 >= 0 passed everyone, even at 100%.

def _draft(db):
    db.tables["course_week_quizzes"][0]["published"] = False


@pytest.mark.parametrize("points", [[], [0], [0, 0]])
def test_a_quiz_worth_no_points_cannot_be_published(db, login, points):
    quiz(db, 100, points)
    _draft(db)
    resp = login("course_manager").patch("/courses/quizzes/q-1", json={"published": True})
    assert (resp.status_code, resp.json()["error"]["message"]) == (400, "quiz_needs_points")
    assert db.tables["course_week_quizzes"][0]["published"] is False


def test_a_quiz_with_one_scored_question_can_be_published(db, login):
    quiz(db, 100, [0, 1])
    _draft(db)
    assert login("course_manager").patch("/courses/quizzes/q-1", json={"published": True}).status_code == 200


def test_the_last_points_of_a_published_quiz_cannot_be_taken_away(db, login):
    quiz(db, 100, [0, 1])
    staff = login("course_manager")
    for resp in (staff.patch("/courses/quizzes/questions/qq-2", json={"points": 0}),
                 staff.delete("/courses/quizzes/questions/qq-2")):
        assert (resp.status_code, resp.json()["error"]["message"]) == (400, "quiz_needs_points")
    assert [q["points"] for q in db.tables["course_week_quiz_questions"]] == [0, 1]
    assert staff.delete("/courses/quizzes/questions/qq-1").status_code in (200, 204)  # worth nothing: fine


def test_a_draft_quiz_can_lose_all_its_points(db, login):
    quiz(db, 100, [1, 1])
    _draft(db)
    staff = login("course_manager")
    assert staff.patch("/courses/quizzes/questions/qq-1", json={"points": 0}).status_code == 200
    assert staff.delete("/courses/quizzes/questions/qq-2").status_code in (200, 204)


def test_a_zero_point_quiz_published_earlier_cannot_be_passed(db, login):
    quiz(db, 100, [0])
    resp = login("student").post("/courses/quizzes/q-1/attempts",
                                 json={"responses": [{"question_id": "qq-1", "value": "false"}]})
    assert (resp.status_code, resp.json()["error"]["message"]) == (400, "quiz_needs_points")
    assert db.tables["course_week_quiz_attempts"] == []
