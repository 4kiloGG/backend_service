from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from schemas.course_curriculum import QuizAttemptAnswer, QuizAttemptSubmitRequest, QuizQuestion
from services.course_curriculum import quizzes


def _build_question() -> QuizQuestion:
    now = datetime.now(timezone.utc)
    return QuizQuestion(
        id="question-1",
        quiz_id="quiz-1",
        question_type="multiple_choice",
        prompt="What is 1+1?",
        options=["2", "3"],
        answer_key="2",
        points=1,
        sequence=1,
        created_at=now,
        updated_at=now,
    )


def test_get_week_quiz_for_student_blocks_unreleased_week(monkeypatch):
    future_release = datetime.now(timezone.utc) + timedelta(days=1)

    monkeypatch.setattr(quizzes, "get_supabase_client", lambda: None)
    monkeypatch.setattr(quizzes, "get_student_id_by_userid", lambda _user_id: "student-1")
    monkeypatch.setattr(
        quizzes,
        "_load_week_and_course",
        lambda _sb, _week_id: {
            "week": {"id": "week-1", "is_published": True, "released_at": future_release},
            "course_id": "course-1",
        },
    )
    monkeypatch.setattr(
        quizzes,
        "_load_quiz_by_week",
        lambda _sb, _week_id: {
            "id": "quiz-1",
            "week_id": "week-1",
            "max_attempts": 2,
            "published": True,
            "passing_score": 1,
        },
    )
    monkeypatch.setattr(quizzes, "_ensure_student_enrolled", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(quizzes, "_list_questions", lambda _sb, _quiz_id: [_build_question()])
    monkeypatch.setattr(quizzes, "_get_attempts", lambda _sb, _quiz_id, _student_id: [])

    with pytest.raises(HTTPException) as exc:
        quizzes.get_week_quiz_for_student("week-1", "user-1", role="student")

    assert exc.value.status_code == 403
    assert exc.value.detail == "week_not_released"


def test_submit_quiz_attempt_blocks_unreleased_week(monkeypatch):
    future_release = datetime.now(timezone.utc) + timedelta(days=1)

    class _DummySB:
        def table(self, _name):
            raise AssertionError("DB insert should not occur when week is unreleased")

    monkeypatch.setattr(quizzes, "get_supabase_client", lambda: _DummySB())
    monkeypatch.setattr(quizzes, "get_student_id_by_userid", lambda _user_id: "student-1")
    monkeypatch.setattr(
        quizzes,
        "_load_quiz_by_id",
        lambda _sb, _quiz_id: {
            "id": "quiz-1",
            "week_id": "week-1",
            "max_attempts": 2,
            "published": True,
            "passing_score": 1,
        },
    )
    monkeypatch.setattr(
        quizzes,
        "_load_week_and_course",
        lambda _sb, _week_id: {
            "week": {"id": "week-1", "is_published": True, "released_at": future_release},
            "course_id": "course-1",
        },
    )
    monkeypatch.setattr(quizzes, "_ensure_student_enrolled", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(quizzes, "_list_questions", lambda _sb, _quiz_id: [_build_question()])
    monkeypatch.setattr(quizzes, "_get_attempts", lambda _sb, _quiz_id, _student_id: [])

    payload = QuizAttemptSubmitRequest(responses=[QuizAttemptAnswer(question_id="question-1", value="2")])

    with pytest.raises(HTTPException) as exc:
        quizzes.submit_quiz_attempt("quiz-1", payload, user_id="user-1")

    assert exc.value.status_code == 403
    assert exc.value.detail == "week_not_released"
