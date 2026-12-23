from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from schemas.batch import BatchHistoryEntry


class GraduationSettingsResponse(BaseModel):
    program_length_years: int


class GraduationSettingsUpdateRequest(BaseModel):
    program_length_years: int = Field(..., ge=1, le=10)


class GraduationCandidate(BaseModel):
    student_id: str
    member_id: Optional[str] = None
    user_id: Optional[str] = None
    full_name: Optional[str] = None
    email: Optional[str] = None
    department: Optional[str] = None
    batch_year: Optional[int] = None
    year_of_study: Optional[int] = None
    account_status: str


class GraduationEligibleResponse(BaseModel):
    ec_year: int
    program_length_years: int
    items: List[GraduationCandidate]


class GraduationRunRequest(BaseModel):
    ec_year: Optional[int] = Field(None, ge=1990, le=2200)
    batch_year: Optional[int] = Field(None, ge=1990, le=2200)
    student_ids: Optional[List[str]] = None


class GraduationRunResponse(BaseModel):
    ec_year: int
    graduated_count: int
    graduated_student_ids: List[str]
    skipped_student_ids: List[str]


class StudentGraduationResponse(BaseModel):
    student_id: str
    account_status: str
    graduated_at: Optional[datetime] = None
    graduated_ec_year: Optional[int] = None


# Yearly wrap (separate figures only; no combined score or ranking per Q30)

class YearlyWrapCourse(BaseModel):
    course_id: str
    run_id: str
    title: Optional[str] = None
    completed_at: Optional[datetime] = None
    sessions_present: int
    sessions_held: int


class YearlyWrapEvent(BaseModel):
    event_id: str
    title: Optional[str] = None
    starts_at: Optional[datetime] = None
    timestamp: datetime


class YearlyWrapYear(BaseModel):
    ec_year: int
    courses_taken: int
    courses_completed: int
    course_sessions_present: int
    course_sessions_held: int
    events_attended: int
    courses: List[YearlyWrapCourse]
    events: List[YearlyWrapEvent]


class YearlyWrapFamily(BaseModel):
    family_id: str
    code: Optional[str] = None
    name: Optional[str] = None
    role: str
    joined_at: Optional[datetime] = None
    left_at: Optional[datetime] = None


class YearlyWrapTotals(BaseModel):
    courses_taken: int
    courses_completed: int
    course_sessions_present: int
    events_attended: int


class YearlyWrapResponse(BaseModel):
    student_id: str
    member_id: Optional[str] = None
    full_name: Optional[str] = None
    batch_year: Optional[int] = None
    joined_on: Optional[date] = None
    year_of_study: Optional[int] = None
    account_status: str
    graduated_at: Optional[datetime] = None
    graduated_ec_year: Optional[int] = None
    available_ec_years: List[int]
    totals: YearlyWrapTotals
    years: List[YearlyWrapYear]
    families: List[YearlyWrapFamily]
    batch_history: List[BatchHistoryEntry]
