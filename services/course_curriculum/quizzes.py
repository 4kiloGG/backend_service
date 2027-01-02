from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import HTTPException

from core.supabase.client import get_supabase_client
from schemas.course_curriculum import (
    CourseWeekQuiz,
    CourseWeekQuizSummary,
    QuizAttemptListResponse,
    QuizAttemptSubmitRequest,
    QuizAttemptSummary,
    QuizQuestion,
    QuizQuestionAdminResponse,
    QuizQuestionCreateRequest,
    QuizQuestionLearner,
    QuizQuestionUpdateRequest,
    WeekQuizCreateRequest,
    WeekQuizLearnerResponse,
    WeekQuizUpdateRequest,
)
from services.utils import get_student_id_by_userid

ADMIN_ROLES = {"admin", "course_manager"}


def _ensure_admin(role: str) -> None:
    if role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="forbidden")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return None


def _week_is_released(week: Dict[str, Any]) -> bool:
    if not week.get("is_published"):
        return False
    released_at = _parse_timestamp(week.get("released_at"))
    if released_at is None:
        return True
    return released_at <= _now()


def _with_defaults(row: Dict[str, Any]) -> Dict[str, Any]:
    data = dict(row)
    if data.get("options") is None:
        data["options"] = []
    if data.get("answer_key") is None:
        data["answer_key"] = None
    return data


def _quiz_from_row(row: Dict[str, Any]) -> CourseWeekQuiz:
    data = dict(row)
    if data.get("created_at") and isinstance(data["created_at"], str):
        data["created_at"] = datetime.fromisoformat(data["created_at"].replace("Z", "+00:00"))
    if data.get("updated_at") and isinstance(data["updated_at"], str):
        data["updated_at"] = datetime.fromisoformat(data["updated_at"].replace("Z", "+00:00"))
    return CourseWeekQuiz(**data)


def _question_from_row(row: Dict[str, Any]) -> QuizQuestion:
    data = _with_defaults(row)
    if data.get("created_at") and isinstance(data["created_at"], str):
        data["created_at"] = datetime.fromisoformat(data["created_at"].replace("Z", "+00:00"))
    if data.get("updated_at") and isinstance(data["updated_at"], str):
        data["updated_at"] = datetime.fromisoformat(data["updated_at"].replace("Z", "+00:00"))
    return QuizQuestion(**data)


def _learner_question(question: QuizQuestion) -> QuizQuestionLearner:
    return QuizQuestionLearner(
        id=question.id,
        question_type=question.question_type,
        prompt=question.prompt,
        options=question.options,
        points=question.points,
        sequence=question.sequence,
    )


def _load_week_and_course(sb, week_id: str) -> Dict[str, Any]:
    week_resp = (
        sb.table("course_weeks")
        .select("id,offering_id,is_published,released_at")
        .eq("id", week_id)
        .single()
        .execute()
    )
    week = week_resp.data
    if not week:
        raise HTTPException(status_code=404, detail="course_week_not_found")
    offering_id = week.get("offering_id")
    if not offering_id:
        raise HTTPException(status_code=400, detail="week_missing_offering")
    offering_resp = (
        sb.table("course_offerings")
        .select("id,course_id")
        .eq("id", offering_id)
        .single()
        .execute()
    )
    offering = offering_resp.data
    if not offering:
        raise HTTPException(status_code=404, detail="course_offering_not_found")
    return {"week": week, "course_id": offering.get("course_id")}


def _load_quiz_by_week(sb, week_id: str) -> Dict[str, Any]:
    resp = (
        sb.table("course_week_quizzes")
        .select("*")
        .eq("week_id", week_id)
        .limit(1)
        .execute()
    )
    rows = resp.data or []
    if not rows:
        raise HTTPException(status_code=404, detail="course_week_quiz_not_found")
    return rows[0]


def _load_quiz_by_id(sb, quiz_id: str) -> Dict[str, Any]:
    resp = (
        sb.table("course_week_quizzes")
        .select("*")
        .eq("id", quiz_id)
        .single()
        .execute()
    )
    data = resp.data
    if not data:
        raise HTTPException(status_code=404, detail="course_week_quiz_not_found")
    return data


def _list_questions(sb, quiz_id: str) -> List[QuizQuestion]:
    resp = (
        sb.table("course_week_quiz_questions")
        .select("*")
        .eq("quiz_id", quiz_id)
        .order("sequence")
        .execute()
    )
    return [_question_from_row(row) for row in resp.data or []]


def _compute_max_score(questions: List[QuizQuestion]) -> int:
    return sum(q.points for q in questions)


def _require_points(questions: List[QuizQuestion]) -> None:
    """A quiz students can take is worth at least one point; with none, 0 of 0 would pass any mark."""
    if _compute_max_score(questions) == 0:
        raise HTTPException(status_code=400, detail="quiz_needs_points")


def _keep_points_if_published(sb, question: Dict[str, Any]) -> None:
    """Refuse to take the points of this question away when a published quiz has no others."""
    if _load_quiz_by_id(sb, question["quiz_id"]).get("published"):
        _require_points([q for q in _list_questions(sb, question["quiz_id"]) if q.id != str(question["id"])])


def _grade_question(question: QuizQuestion, response_value: Any) -> bool:
    if response_value is None:
        return False
    correct = question.answer_key
    if question.question_type in {"multiple_choice", "true_false"}:
        return response_value == correct
    if question.question_type == "multi_select":
        response_set = sorted(response_value) if isinstance(response_value, list) else [response_value]
        correct_set = sorted(correct or [])
        return response_set == correct_set
    if question.question_type == "short_answer":
        return str(response_value).strip().lower() == str(correct).strip().lower()
    return False


def get_week_quiz_admin(week_id: str, role: str) -> QuizQuestionAdminResponse:
    _ensure_admin(role)
    sb = get_supabase_client()
    quiz_row = _load_quiz_by_week(sb, week_id)
    quiz = _quiz_from_row(quiz_row)
    questions = _list_questions(sb, quiz.id)
    return QuizQuestionAdminResponse(quiz=quiz, questions=questions)


def create_week_quiz(week_id: str, payload: WeekQuizCreateRequest, role: str, user_id: str) -> QuizQuestionAdminResponse:
    _ensure_admin(role)
    sb = get_supabase_client()
    # ensure no existing quiz
    existing = (
        sb.table("course_week_quizzes")
        .select("id")
        .eq("week_id", week_id)
        .limit(1)
        .execute()
    )
    if existing.data:
        raise HTTPException(status_code=400, detail="quiz_already_exists")
    _load_week_and_course(sb, week_id)
    insert_data = {
        "week_id": week_id,
        "title": payload.title,
        "description": payload.description,
        "passing_score": payload.passing_score,
        "time_limit_minutes": payload.time_limit_minutes,
        "max_attempts": payload.max_attempts,
        "created_by": user_id,
        "updated_by": user_id,
        "created_at": _now().isoformat(),
        "updated_at": _now().isoformat(),
    }
    resp = sb.table("course_week_quizzes").insert(insert_data).execute()
    row = resp.data[0] if isinstance(resp.data, list) else resp.data
    quiz = _quiz_from_row(row)
    return QuizQuestionAdminResponse(quiz=quiz, questions=[])


def update_week_quiz(quiz_id: str, payload: WeekQuizUpdateRequest, role: str, user_id: str) -> QuizQuestionAdminResponse:
    _ensure_admin(role)
    sb = get_supabase_client()
    quiz_row = _load_quiz_by_id(sb, quiz_id)
    update_data = {
        k: v
        for k, v in payload.model_dump(exclude_unset=True).items()
        if v is not None or isinstance(v, bool)
    }
    if not update_data:
        quiz = _quiz_from_row(quiz_row)
        questions = _list_questions(sb, quiz.id)
        return QuizQuestionAdminResponse(quiz=quiz, questions=questions)
    if update_data.get("published"):
        _require_points(_list_questions(sb, quiz_id))
    update_data["updated_at"] = _now().isoformat()
    update_data["updated_by"] = user_id
    sb.table("course_week_quizzes").update(update_data).eq("id", quiz_id).execute()
    updated = _load_quiz_by_id(sb, quiz_id)
    quiz = _quiz_from_row(updated)
    questions = _list_questions(sb, quiz.id)
    return QuizQuestionAdminResponse(quiz=quiz, questions=questions)


def delete_week_quiz(week_id: str, role: str) -> None:
    _ensure_admin(role)
    sb = get_supabase_client()
    quiz_row = _load_quiz_by_week(sb, week_id)
    sb.table("course_week_quizzes").delete().eq("id", quiz_row["id"]).execute()


def create_quiz_question(quiz_id: str, payload: QuizQuestionCreateRequest, role: str) -> QuizQuestion:
    _ensure_admin(role)
    sb = get_supabase_client()
    _load_quiz_by_id(sb, quiz_id)
    sequence = payload.sequence
    if sequence is None:
        resp = (
            sb.table("course_week_quiz_questions")
            .select("sequence")
            .eq("quiz_id", quiz_id)
            .order("sequence", desc=True)
            .limit(1)
            .execute()
        )
        last = resp.data[0]["sequence"] if resp.data else 0
        sequence = (last or 0) + 1
    insert_data = {
        "quiz_id": quiz_id,
        "question_type": payload.question_type,
        "prompt": payload.prompt,
        "options": payload.options,
        "answer_key": payload.answer_key,
        "points": payload.points,
        "sequence": sequence,
    }
    resp = sb.table("course_week_quiz_questions").insert(insert_data).execute()
    row = resp.data[0] if isinstance(resp.data, list) else resp.data
    return _question_from_row(row)


def update_quiz_question(question_id: str, payload: QuizQuestionUpdateRequest, role: str) -> QuizQuestion:
    _ensure_admin(role)
    sb = get_supabase_client()
    current_resp = (
        sb.table("course_week_quiz_questions")
        .select("*")
        .eq("id", question_id)
        .single()
        .execute()
    )
    current = current_resp.data
    if not current:
        raise HTTPException(status_code=404, detail="quiz_question_not_found")
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        return _question_from_row(current)
    if update_data.get("points") == 0 and current["points"]:
        _keep_points_if_published(sb, current)
    sb.table("course_week_quiz_questions").update(update_data).eq("id", question_id).execute()
    refreshed = (
        sb.table("course_week_quiz_questions")
        .select("*")
        .eq("id", question_id)
        .single()
        .execute()
    ).data
    return _question_from_row(refreshed)


def delete_quiz_question(question_id: str, role: str) -> None:
    _ensure_admin(role)
    sb = get_supabase_client()
    rows = sb.table("course_week_quiz_questions").select("id,quiz_id,points").eq("id", question_id).execute().data
    if rows and rows[0]["points"]:
        _keep_points_if_published(sb, rows[0])
    sb.table("course_week_quiz_questions").delete().eq("id", question_id).execute()


def get_week_quiz_summary(week_id: str, role: str) -> CourseWeekQuizSummary:
    sb = get_supabase_client()
    try:
        quiz_row = _load_quiz_by_week(sb, week_id)
    except HTTPException:
        return CourseWeekQuizSummary(quiz=None, question_count=0, max_score=0)
    quiz = _quiz_from_row(quiz_row)
    questions = _list_questions(sb, quiz.id)
    return CourseWeekQuizSummary(quiz=quiz, question_count=len(questions), max_score=_compute_max_score(questions))


def _ensure_student_enrolled(sb, course_id: str, student_id: str) -> None:
    resp = (
        sb.table("course_enrollments")
        .select("student_id", count="exact")
        .eq("course_id", course_id)
        .eq("student_id", student_id)
        .limit(1)
        .execute()
    )
    count = getattr(resp, "count", None)
    has_row = bool(resp.data)
    if (count is not None and count <= 0) or (count is None and not has_row):
        raise HTTPException(status_code=403, detail="not_enrolled")


def _get_attempts(sb, quiz_id: str, student_id: str) -> List[QuizAttemptSummary]:
    resp = (
        sb.table("course_week_quiz_attempts")
        .select("id,quiz_id,student_id,status,score,max_score,attempt_number,started_at,submitted_at")
        .eq("quiz_id", quiz_id)
        .eq("student_id", student_id)
        .order("attempt_number")
        .execute()
    )
    attempts: List[QuizAttemptSummary] = []
    for row in resp.data or []:
        attempts.append(
            QuizAttemptSummary(
                attempt_id=row["id"],
                quiz_id=row["quiz_id"],
                student_id=row["student_id"],
                status=row.get("status", "submitted"),
                score=row.get("score", 0),
                max_score=row.get("max_score", 0),
                passed=row.get("status") == "passed",
                attempt_number=row.get("attempt_number", len(attempts) + 1),
                started_at=row.get("started_at"),
                submitted_at=row.get("submitted_at"),
            )
        )
    return attempts


def get_week_quiz_for_student(week_id: str, user_id: str, role: str) -> WeekQuizLearnerResponse:
    sb = get_supabase_client()
    student_id = get_student_id_by_userid(user_id)
    if not student_id:
        raise HTTPException(status_code=404, detail="student_not_found")
    meta = _load_week_and_course(sb, week_id)
    week = meta["week"]
    course_id = meta["course_id"]
    if role not in ADMIN_ROLES and not _week_is_released(week):
        raise HTTPException(status_code=403, detail="week_not_released")
    _ensure_student_enrolled(sb, course_id, student_id)
    quiz_row = _load_quiz_by_week(sb, week_id)
    if not quiz_row.get("published") and role not in ADMIN_ROLES:
        raise HTTPException(status_code=404, detail="course_week_quiz_not_found")
    quiz = _quiz_from_row(quiz_row)
    questions = _list_questions(sb, quiz.id)
    attempts = _get_attempts(sb, quiz.id, student_id)
    max_attempts = quiz.max_attempts
    attempt_number = len(attempts) + 1
    passed_attempt = next((a for a in reversed(attempts) if a.passed), None)
    if passed_attempt:
        attempt_number = passed_attempt.attempt_number
    remaining = max(0, max_attempts - len(attempts))
    status = attempts[-1].status if attempts else "not_started"
    last_score = attempts[-1].score if attempts else None
    last_max_score = attempts[-1].max_score if attempts else None
    learner_questions = [_learner_question(q) for q in questions]
    return WeekQuizLearnerResponse(
        quiz=quiz,
        questions=learner_questions,
        attempt_number=attempt_number,
        max_attempts=max_attempts,
        remaining_attempts=remaining,
        status=status,
        last_score=last_score,
        last_max_score=last_max_score,
    )


def submit_quiz_attempt(quiz_id: str, payload: QuizAttemptSubmitRequest, user_id: str) -> QuizAttemptSummary:
    sb = get_supabase_client()
    student_id = get_student_id_by_userid(user_id)
    if not student_id:
        raise HTTPException(status_code=404, detail="student_not_found")
    quiz_row = _load_quiz_by_id(sb, quiz_id)
    if not quiz_row.get("published"):
        raise HTTPException(status_code=403, detail="quiz_not_published")
    week_id = quiz_row.get("week_id")
    if not week_id:
        raise HTTPException(status_code=400, detail="quiz_missing_week")
    meta = _load_week_and_course(sb, week_id)
    course_id = meta["course_id"]
    if not _week_is_released(meta["week"]):
        raise HTTPException(status_code=403, detail="week_not_released")
    _ensure_student_enrolled(sb, course_id, student_id)
    questions = _list_questions(sb, quiz_id)
    if not questions:
        raise HTTPException(status_code=400, detail="quiz_missing_questions")
    _require_points(questions)
    attempts = _get_attempts(sb, quiz_id, student_id)
    passed = next((a for a in attempts if a.passed), None)
    if passed:
        raise HTTPException(status_code=400, detail="quiz_already_passed")
    if len(attempts) >= quiz_row.get("max_attempts", 1):
        raise HTTPException(status_code=400, detail="attempt_limit_reached")
    response_map = {ans.question_id: ans.value for ans in payload.responses}
    score = 0
    for question in questions:
        if _grade_question(question, response_map.get(question.id)):
            score += question.points
    max_score = _compute_max_score(questions)
    passed_flag = score * 100 >= quiz_row.get("passing_score", 0) * max_score  # the pass mark is a percentage
    attempt_number = len(attempts) + 1
    insert_data = {
        "quiz_id": quiz_id,
        "student_id": student_id,
        "attempt_number": attempt_number,
        "status": "passed" if passed_flag else "failed",
        "score": score,
        "max_score": max_score,
        "responses": [resp.model_dump() for resp in payload.responses],
        "started_at": _now().isoformat(),
        "submitted_at": _now().isoformat(),
    }
    resp = sb.table("course_week_quiz_attempts").insert(insert_data).execute()
    row = resp.data[0] if isinstance(resp.data, list) else resp.data
    return QuizAttemptSummary(
        attempt_id=row["id"],
        quiz_id=quiz_id,
        student_id=student_id,
        status=row.get("status", "submitted"),
        score=row.get("score", score),
        max_score=row.get("max_score", max_score),
        passed=passed_flag,
        attempt_number=attempt_number,
        started_at=row.get("started_at", _now()),
        submitted_at=row.get("submitted_at", _now()),
    )


def list_my_quiz_attempts(quiz_id: str, user_id: str) -> QuizAttemptListResponse:
    """The caller's own attempts at a quiz, newest first."""
    sb = get_supabase_client()
    student_id = get_student_id_by_userid(user_id)
    if not student_id:
        raise HTTPException(status_code=404, detail="student_not_found")
    _load_quiz_by_id(sb, quiz_id)
    return QuizAttemptListResponse(attempts=list(reversed(_get_attempts(sb, quiz_id, student_id))))


def list_quiz_attempts(quiz_id: str, role: str) -> QuizAttemptListResponse:
    _ensure_admin(role)
    sb = get_supabase_client()
    resp = (
        sb.table("course_week_quiz_attempts")
        .select("id,quiz_id,student_id,status,score,max_score,attempt_number,started_at,submitted_at")
        .eq("quiz_id", quiz_id)
        .order("started_at", desc=True)
        .limit(200)
        .execute()
    )
    attempts = [
        QuizAttemptSummary(
            attempt_id=row["id"],
            quiz_id=row["quiz_id"],
            student_id=row["student_id"],
            status=row.get("status", "submitted"),
            score=row.get("score", 0),
            max_score=row.get("max_score", 0),
            passed=row.get("status") == "passed",
            attempt_number=row.get("attempt_number", 1),
            started_at=row.get("started_at"),
            submitted_at=row.get("submitted_at"),
        )
        for row in resp.data or []
    ]
    return QuizAttemptListResponse(attempts=attempts)
