from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CourseWeekSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    id: str
    offering_id: str
    week_number: int
    title: str | None = None
    is_published: bool = False
    released_at: datetime | None = None


class CourseWeekDetail(CourseWeekSummary):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    notes: str | None = None
    created_at: datetime
