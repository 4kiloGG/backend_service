from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import date, datetime
import uuid

class Course(BaseModel):
    id: str
    code: str
    title: str
    description: str | None = None
    status: str
    cover_image_url: str | None = None
    created_at: datetime


class CourseRecording(BaseModel):
    id: str
    course_id: str
    title: str
    session_date: date | None = None
    audio_url: str
    cover_image_url: str | None = None
    duration_sec: int | None = None
    created_at: datetime




class RecordingComment(BaseModel):
    id: str
    recording_id: str
    student_id: str
    body: str
    sentiment: str
    created_at: datetime
    parent_id: str | None = None
    reply_count: int = 0


class MyCourseSummary(BaseModel):
    course_id: str
    code: str
    title: str
    status: str
    completed_at: datetime | None = None


class MyCoursesResponse(BaseModel):
    items: List[MyCourseSummary]


class CourseRecordingsListResponse(BaseModel):
    items: List[CourseRecording]



class RecordingCommentsListResponse(BaseModel):
    comments: List[RecordingComment]
    next_cursor: str | None = None
    has_more: bool = False


class CreateRecordingRequest(BaseModel):
    title: str
    session_date: date | None = None
    audio_url: str
    cover_image_url: str | None = None
    duration_sec: int | None = None

class CreateCourseRequest(BaseModel):
    """Request to create a course.

    Code is now auto-generated server-side (pattern: CRS-XXXXXX) and MUST NOT be supplied by client.
    """
    title: str
    description: str | None = None
    cover_image_url: str | None = None

class CreateCourseResponse(BaseModel):
    course: Course

class UpdateCourseRequest(BaseModel):
    title: str | None = None
    description: str | None = None
    status: str | None = None
    cover_image_url: str | None = None

class UpdateCourseResponse(BaseModel):
    course: Course

class EnrollmentUpsertRequest(BaseModel):
    student_ids: list[str]
    completed: bool | None = None  # If provided and true -> set completed_at

class EnrollmentUpsertResponse(BaseModel):
    added: int
    already: int
    marked_completed: int

class RecordingDetailResponse(BaseModel):
    recording: CourseRecording


class EnrollmentListItem(BaseModel):
    student_id: str
    completed_at: datetime | None = None
    student_name: str | None = None
    academic_year: str | None = None


class EnrollmentListResponse(BaseModel):
    items: List[EnrollmentListItem]


class CreateRecordingResponse(BaseModel):
    recording: CourseRecording


class CreateRecordingCommentRequest(BaseModel):
    body: str
    sentiment: str = Field(default="neutral", pattern="^(neutral|question|emotion|insight)$")


class CreateRecordingCommentResponse(BaseModel):
    comment: RecordingComment


class AdminCoursesListResponse(BaseModel):
    items: List[Course]


class CourseDetailResponse(BaseModel):
    course: Course


class DeleteEnrollmentResponse(BaseModel):
    deleted: bool
    enrollment_id: str
