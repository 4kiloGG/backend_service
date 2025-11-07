"""Pydantic schemas for the revamped course curriculum domain."""

from .offerings import CourseOfferingBase, CourseOfferingDetail
from .weeks import CourseWeekSummary, CourseWeekDetail
from .chapters import CourseChapterSummary, CourseChapterSessionSummary
from .content import SessionBlock, SessionResource, SessionContentBundle
from .responses import (
    CourseCurriculumResponse,
    CourseWeekWithSessionsResponse,
    SessionWithChapter,
    CurrentSessionWindowResponse,
)
from .requests import (
    CourseOfferingCreateRequest,
    CourseOfferingUpdateRequest,
    CourseWeekCreateRequest,
    CourseWeekPublishRequest,
    ChapterCreateRequest,
    ChapterSessionCreateRequest,
    ChapterSessionUpdateRequest,
    SessionBlockCreateRequest,
    SessionBlockUpdateRequest,
    SessionResourceCreateRequest,
    SessionResourceUpdateRequest,
)

__all__ = [
    "CourseOfferingBase",
    "CourseOfferingDetail",
    "CourseWeekSummary",
    "CourseWeekDetail",
    "CourseChapterSummary",
    "CourseChapterSessionSummary",
    "SessionBlock",
    "SessionResource",
    "SessionContentBundle",
    "SessionWithChapter",
    "CourseCurriculumResponse",
    "CourseWeekWithSessionsResponse",
    "CurrentSessionWindowResponse",
    "CourseOfferingCreateRequest",
    "CourseOfferingUpdateRequest",
    "CourseWeekCreateRequest",
    "CourseWeekPublishRequest",
    "ChapterCreateRequest",
    "ChapterSessionCreateRequest",
    "ChapterSessionUpdateRequest",
    "SessionBlockCreateRequest",
    "SessionBlockUpdateRequest",
    "SessionResourceCreateRequest",
    "SessionResourceUpdateRequest",
]
