"""Attendance analytics & scorecard schemas (Q30).

Separate figures only: no combined score and no ranking.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class ScorecardRunItem(BaseModel):
    run_id: str
    course_id: str
    course_title: Optional[str] = None
    ec_year: int
    batch_year: Optional[int] = None
    status: str
    completed_at: Optional[datetime] = None
    present_count: int
    week_count: int
    attendance_rate_pct: Optional[float] = None


class ScorecardCourseSummary(BaseModel):
    courses_registered: int
    courses_completed: int
    sessions_present: int
    sessions_held: int
    attendance_rate_pct: Optional[float] = None
    runs: List[ScorecardRunItem]


class ScorecardEventItem(BaseModel):
    event_id: str
    title: Optional[str] = None
    starts_at: Optional[datetime] = None
    timestamp: datetime
    method: str


class ScorecardEventSummary(BaseModel):
    events_attended: int
    events_held: int
    attendance_rate_pct: Optional[float] = None
    events: List[ScorecardEventItem]


class StudentScorecardResponse(BaseModel):
    student_id: str
    member_id: Optional[str] = None
    full_name: Optional[str] = None
    batch_year: Optional[int] = None
    year_of_study: Optional[int] = None
    account_status: str
    ec_year: Optional[int] = None
    available_ec_years: List[int]
    course_attendance: ScorecardCourseSummary
    event_attendance: ScorecardEventSummary


class RunWeekTurnout(BaseModel):
    week_number: int
    title: Optional[str] = None
    present_count: int
    registered_count: int
    attendance_rate_pct: Optional[float] = None


class RunStudentAttendance(BaseModel):
    student_id: str
    member_id: Optional[str] = None
    student_name: Optional[str] = None
    batch_year: Optional[int] = None
    present_count: int
    held_count: int
    attendance_rate_pct: Optional[float] = None


class RunAttendanceAnalyticsResponse(BaseModel):
    run_id: str
    course_id: str
    course_title: Optional[str] = None
    ec_year: int
    batch_year: Optional[int] = None
    status: str
    registered_count: int
    held_weeks: int
    total_checkins: int
    average_attendance_rate_pct: Optional[float] = None
    weeks: List[RunWeekTurnout]
    students: List[RunStudentAttendance]


class OverviewCourseRunItem(BaseModel):
    run_id: str
    course_id: str
    course_title: Optional[str] = None
    ec_year: int
    batch_year: Optional[int] = None
    status: str
    registered_count: int
    held_weeks: int
    total_checkins: int
    average_attendance_rate_pct: Optional[float] = None


class OverviewEventItem(BaseModel):
    event_id: str
    title: Optional[str] = None
    event_type_id: Optional[str] = None
    event_type_name: Optional[str] = None
    starts_at: Optional[datetime] = None
    attendee_count: int


class OverviewCourseTotals(BaseModel):
    total_runs: int
    total_registrations: int
    total_held_weeks: int
    total_checkins: int


class OverviewEventTotals(BaseModel):
    total_events: int
    total_checkins: int


class AttendanceOverviewResponse(BaseModel):
    ec_year: int
    batch_year: Optional[int] = None
    active_student_count: int
    course_totals: OverviewCourseTotals
    event_totals: OverviewEventTotals
    course_runs: List[OverviewCourseRunItem]
    events: List[OverviewEventItem]
