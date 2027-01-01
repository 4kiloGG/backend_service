from __future__ import annotations

from datetime import datetime
from typing import Any, List, Literal

from pydantic import BaseModel, Field, validator

QuizQuestionType = Literal["multiple_choice", "multi_select", "true_false", "short_answer"]


class CourseWeekQuiz(BaseModel):
    id: str
    week_id: str
    title: str
    description: str | None = None
    passing_score: int = Field(ge=0, description="Pass mark: percent of the quiz's points")
    time_limit_minutes: int | None = Field(default=None, gt=0)
    max_attempts: int = Field(default=1, gt=0)
    published: bool
    created_by: str | None = None
    updated_by: str | None = None
    created_at: datetime
    updated_at: datetime


class CourseWeekQuizSummary(BaseModel):
    quiz: CourseWeekQuiz | None = None
    question_count: int = 0
    max_score: int = 0


class WeekQuizCreateRequest(BaseModel):
    title: str
    description: str | None = None
    passing_score: int = Field(default=0, ge=0, le=100, description="Pass mark: percent of the quiz's points")
    time_limit_minutes: int | None = Field(default=None, gt=0)
    max_attempts: int = Field(default=1, gt=0)


class WeekQuizUpdateRequest(BaseModel):
    title: str | None = None
    description: str | None = None
    passing_score: int | None = Field(default=None, ge=0, le=100, description="Pass mark: percent of the quiz's points")
    time_limit_minutes: int | None = Field(default=None, gt=0)
    max_attempts: int | None = Field(default=None, gt=0)
    published: bool | None = None


class WeekQuizPublishRequest(BaseModel):
    publish: bool


class QuizQuestion(BaseModel):
    id: str
    quiz_id: str
    question_type: QuizQuestionType
    prompt: str
    options: List[str] = Field(default_factory=list)
    answer_key: Any
    points: int = Field(default=1, ge=0)
    sequence: int = Field(default=1, ge=1)
    created_at: datetime
    updated_at: datetime | None = None


class QuizQuestionCreateRequest(BaseModel):
    question_type: QuizQuestionType
    prompt: str
    options: List[str] = Field(default_factory=list)
    answer_key: Any
    points: int = Field(default=1, ge=0)
    sequence: int | None = None

    @validator("options", always=True)
    def validate_options(cls, value, values):
        qtype: QuizQuestionType = values.get("question_type")  # type: ignore[assignment]
        if qtype in {"multiple_choice", "multi_select", "true_false"} and not value:
            raise ValueError("options are required for selection question types")
        return value


class QuizQuestionUpdateRequest(BaseModel):
    prompt: str | None = None
    options: List[str] | None = None
    answer_key: Any | None = None
    points: int | None = Field(default=None, ge=0)
    sequence: int | None = Field(default=None, ge=1)


class QuizQuestionAdminResponse(BaseModel):
    quiz: CourseWeekQuiz
    questions: List[QuizQuestion]


class QuizQuestionLearner(BaseModel):
    id: str
    question_type: QuizQuestionType
    prompt: str
    options: List[str] = Field(default_factory=list)
    points: int = Field(default=1, ge=0)
    sequence: int = Field(default=1, ge=1)


class WeekQuizLearnerResponse(BaseModel):
    quiz: CourseWeekQuiz
    questions: List[QuizQuestionLearner]
    attempt_number: int
    max_attempts: int
    remaining_attempts: int
    status: str
    last_score: int | None = None
    last_max_score: int | None = None


class QuizAttemptAnswer(BaseModel):
    question_id: str
    value: Any


class QuizAttemptSubmitRequest(BaseModel):
    responses: List[QuizAttemptAnswer]


class QuizAttemptSummary(BaseModel):
    attempt_id: str
    quiz_id: str
    student_id: str
    status: str
    score: int
    max_score: int
    passed: bool
    attempt_number: int
    started_at: datetime
    submitted_at: datetime | None = None


class QuizAttemptListResponse(BaseModel):
    attempts: List[QuizAttemptSummary]