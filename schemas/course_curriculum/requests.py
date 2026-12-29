from __future__ import annotations

from datetime import time
from typing import Any, Dict

from pydantic import BaseModel, Field

from .content import SessionBlockType, SessionResourceType
from .offerings import MeetingDay


class CourseOfferingCreateRequest(BaseModel):
    run_id: str | None = None  # course run this offering belongs to; defaults to the course's current run
    label: str | None = None
    cohort: str | None = None
    meeting_day: MeetingDay
    meeting_time: time
    timezone: str
    attendance_window_minutes: int = Field(default=30, ge=0, le=180)
    release_offset_minutes: int = Field(default=0, ge=0, le=720)


class CourseOfferingUpdateRequest(BaseModel):
    label: str | None = None
    cohort: str | None = None
    meeting_day: MeetingDay | None = None
    meeting_time: time | None = None
    timezone: str | None = None
    attendance_window_minutes: int | None = Field(default=None, ge=0, le=180)
    release_offset_minutes: int | None = Field(default=None, ge=0, le=720)


class CourseWeekCreateRequest(BaseModel):
    week_number: int = Field(ge=1)
    title: str | None = None
    notes: str | None = None


class CourseWeekPublishRequest(BaseModel):
    publish: bool


class ChapterCreateRequest(BaseModel):
    sequence: int = Field(ge=1)
    title: str
    description: str | None = None
    learning_objectives: list[str] | None = None


class ChapterSessionCreateRequest(BaseModel):
    chapter_id: str
    week_id: str | None = None
    sequence_in_week: int = Field(ge=1)
    continuation_of: str | None = None
    session_title: str | None = None
    session_overview: str | None = None
    is_final_segment: bool | None = None


class ChapterSessionUpdateRequest(BaseModel):
    chapter_id: str | None = None
    week_id: str | None = None
    sequence_in_week: int | None = Field(default=None, ge=1)
    continuation_of: str | None = None
    session_title: str | None = None
    session_overview: str | None = None
    is_final_segment: bool | None = None


class SessionBlockCreateRequest(BaseModel):
    block_type: SessionBlockType
    heading: str | None = None
    content: Dict[str, Any] = Field(default_factory=dict)
    sequence: int = Field(default=1, ge=1)


class SessionBlockUpdateRequest(BaseModel):
    block_type: SessionBlockType | None = None
    heading: str | None = None
    content: Dict[str, Any] | None = None
    sequence: int | None = Field(default=None, ge=1)


class SessionResourceCreateRequest(BaseModel):
    resource_type: SessionResourceType
    title: str
    description: str | None = None
    url: str | None = None
    storage_path: str | None = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SessionResourceUpdateRequest(BaseModel):
    resource_type: SessionResourceType | None = None
    title: str | None = None
    description: str | None = None
    url: str | None = None
    storage_path: str | None = None
    metadata: Dict[str, Any] | None = None
