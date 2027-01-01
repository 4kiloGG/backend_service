from pydantic import BaseModel, Field, model_validator
from typing import Any, Dict, List
from datetime import date, datetime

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
    author_name: str | None = None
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


class CourseResource(BaseModel):
    id: str
    course_id: str
    offering_id: str | None = None
    session_id: str | None = None
    block_id: str | None = None
    resource_type: str
    title: str
    description: str | None = None
    url: str | None = None
    storage_path: str | None = None
    cover_image_url: str | None = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    session_date: date | None = None
    duration_sec: int | None = None
    created_at: datetime
    updated_at: datetime | None = None
    week_number: int | None = None
    session_sequence_in_week: int | None = None
    session_title: str | None = None
    chapter_title: str | None = None


class CourseResourcesListResponse(BaseModel):
    items: List[CourseResource]


class CreateCourseResourceRequest(BaseModel):
    title: str
    resource_type: str = Field(pattern="^(pdf|audio|video|image|link|document|other)$")
    description: str | None = None
    session_date: date | None = None
    url: str | None = None
    storage_path: str | None = None
    cover_image_url: str | None = None
    duration_sec: int | None = Field(default=None, ge=0)
    metadata: Dict[str, Any] | None = None
    session_id: str | None = None
    block_id: str = Field(description="The session block the resource belongs to")

    @model_validator(mode="after")
    def _needs_a_target(self):
        if not self.url and not self.storage_path:
            raise ValueError("url or storage_path is required")
        return self


class CreateCourseResourceResponse(BaseModel):
    resource: CourseResource


class ResourceDetailResponse(BaseModel):
    resource: CourseResource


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
    run_id: str | None = None  # course run to register into; defaults to the course's current run
    completed: bool | None = None  # If provided and true -> set completed_at

class EnrollmentUpsertResponse(BaseModel):
    added: int
    already: int
    marked_completed: int

class RecordingDetailResponse(BaseModel):
    recording: CourseRecording


class EnrollmentListItem(BaseModel):
    id: str | None = None
    student_id: str
    member_id: str | None = None
    student_name: str | None = None
    department: str | None = None
    academic_year: str | None = None
    batch_year: int | None = None
    year_of_study: int | None = None
    gender: str | None = None
    enrolled_at: datetime | None = None
    completed_at: datetime | None = None


class EnrollmentListResponse(BaseModel):
    items: List[EnrollmentListItem]


class EnrollmentCandidate(BaseModel):
    student_id: str
    member_id: str | None = None
    student_name: str | None = None
    department: str | None = None
    academic_year: str | None = None
    batch_year: int | None = None
    year_of_study: int | None = None
    gender: str | None = None


class EnrollmentCandidatesResponse(BaseModel):
    items: List[EnrollmentCandidate]


class CreateRecordingResponse(BaseModel):
    recording: CourseRecording


class CreateRecordingCommentRequest(BaseModel):
    body: str
    sentiment: str = Field(default="neutral", pattern="^(neutral|question|emotion|insight)$")
    parent_id: str | None = None


class CreateRecordingCommentResponse(BaseModel):
    comment: RecordingComment


class AdminCoursesListResponse(BaseModel):
    items: List[Course]


class CourseDetailResponse(BaseModel):
    course: Course


class DeleteEnrollmentResponse(BaseModel):
    deleted: bool
    enrollment_id: str


