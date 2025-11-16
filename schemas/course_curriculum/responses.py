from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict

from .chapters import CourseChapterSummary, CourseChapterSessionSummary
from .content import SessionBlock
from .offerings import CourseOfferingDetail
from .weeks import CourseWeekDetail
from .quizzes import CourseWeekQuizSummary


class SessionWithChapter(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    session: CourseChapterSessionSummary
    chapter: CourseChapterSummary
    blocks: list[SessionBlock] = Field(default_factory=list)


class CourseWeekWithSessionsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    week: CourseWeekDetail
    sessions: list[SessionWithChapter] = Field(default_factory=list)
    quiz_summary: CourseWeekQuizSummary | None = None


class CourseCurriculumResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    offering: CourseOfferingDetail
    weeks: list[CourseWeekWithSessionsResponse] = Field(default_factory=list)


class CurrentSessionWindowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    offering_id: str
    window_open: bool
    window_starts_at: datetime
    window_ends_at: datetime
    timezone: str
    week: CourseWeekWithSessionsResponse | None = None
