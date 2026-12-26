from __future__ import annotations

from datetime import datetime, time
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict


MeetingDay = Literal[
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]


class CourseOfferingBase(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    id: str
    course_id: str
    run_id: str | None = None
    label: str | None = None
    cohort: str | None = None
    meeting_day: MeetingDay
    meeting_time: time
    timezone: str
    attendance_window_minutes: int = Field(ge=0)
    release_offset_minutes: int = Field(ge=0)
    created_at: datetime
    updated_at: datetime


class CourseOfferingDetail(CourseOfferingBase):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    upcoming_week_number: int | None = None
    total_weeks: int = 0
