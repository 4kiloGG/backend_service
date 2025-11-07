from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict


class CourseChapterSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    id: str
    course_id: str
    sequence: int = Field(ge=1)
    title: str
    description: str | None = None
    learning_objectives: list[str] | None = None
    created_at: datetime


class CourseChapterSessionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    id: str
    chapter_id: str
    week_id: str
    sequence_in_week: int = Field(ge=1)
    continuation_of: str | None = None
    session_title: str | None = None
    session_overview: str | None = None
    is_final_segment: bool = False
    created_at: datetime
