from __future__ import annotations
from pydantic import BaseModel, Field, model_validator
from typing import Optional, List, Literal
from datetime import datetime

AttendanceMethod = Literal['qr', 'manual']

class AttendanceCreateQRRequest(BaseModel):
    qr_code: str = Field(..., description="The scanned QR text")
    student_id: Optional[str] = Field(None, description="Ignored: the student is always the caller. Older app builds send it.")

class AttendanceCreateManualRequest(BaseModel):
    """Mark students present by hand, for one week of an offering or for one event."""

    course_offering_id: Optional[str] = Field(None, description="Offering whose week is marked (give week_id too)")
    week_id: Optional[str] = Field(None, description="The offering's Course Week; required with course_offering_id")
    event_id: Optional[str] = Field(None, description="Event to mark (instead of an offering)")
    student_ids: List[str] = Field(..., min_length=1, description="Students to mark present")

    @model_validator(mode='after')
    def validate_target(self):
        if bool(self.course_offering_id) == bool(self.event_id):
            raise ValueError("Provide exactly one of course_offering_id or event_id")
        if self.course_offering_id and not self.week_id:
            raise ValueError("week_id is required with course_offering_id")
        if self.event_id and self.week_id:
            raise ValueError("week_id is only for course_offering_id")
        return self

class AttendanceResponse(BaseModel):
    id: str
    student_id: str
    course_id: Optional[str] = None
    course_offering_id: Optional[str] = None
    event_id: Optional[str] = None
    week_id: Optional[str] = None
    run_id: Optional[str] = Field(None, description="Course run this record counts for; null for events and older records")
    week_number: Optional[int] = Field(None, description="Week of the run this record counts for")
    timestamp: datetime
    method: AttendanceMethod
    recorded_by: Optional[str] = None
    student_name: Optional[str] = Field(None, description="Only on the staff list")
    member_id: Optional[str] = Field(None, description="Only on the staff list")

ManualOutcome = Literal['marked', 'already_marked', 'not_registered', 'student_not_found']


class ManualMarkResult(BaseModel):
    student_id: str
    outcome: ManualOutcome = Field(
        ...,
        description="marked: a record was made; already_marked: the student already counts for this week or event "
        "(record is that one); not_registered: not registered in the offering's run; student_not_found: unknown id",
    )
    record: Optional[AttendanceResponse] = None


class RosterStudent(BaseModel):
    id: str
    full_name: Optional[str] = None
    member_id: Optional[str] = None
    batch_year: Optional[int] = None
    year_of_study: Optional[int] = None
    already_marked: bool = Field(False, description="Already counts for this week or event")


class RosterWeek(BaseModel):
    id: str
    week_number: int
    title: Optional[str] = None


class MarkingRosterResponse(BaseModel):
    """Who can be marked by hand, and for an offering, its weeks."""

    students: List[RosterStudent]
    weeks: List[RosterWeek]


class AttendanceQueryResponse(BaseModel):
    records: List[AttendanceResponse]
    next_cursor: Optional[str] = None
    has_more: bool = False

class QRCodeResponse(BaseModel):
    qr_code: str = Field(..., description="Base64 encoded PNG image of the QR code")
    payload: str = Field(..., description="The encoded payload in the QR code")
    target_type: Literal['course', 'event', 'offering'] = Field(..., description="Whether this QR code is for a course, offering, or event")
    target_id: str = Field(..., description="The ID of the offering or event")
    expires_at: datetime = Field(..., description="When this code stops being shown; fetch the next one before then")


class AttendanceWeek(BaseModel):
    week_number: int
    title: Optional[str] = Field(None, description="The week's title at the offering that held it")
    present: bool
    timestamp: Optional[datetime] = Field(None, description="When the student was marked present")
    method: Optional[AttendanceMethod] = None
    course_offering_id: Optional[str] = Field(None, description="The offering the student attended that week")


class RunAttendance(BaseModel):
    run_id: str
    course_id: str
    course_title: Optional[str] = None
    ec_year: int
    batch_year: Optional[int] = None
    status: str
    weeks: List[AttendanceWeek] = Field(
        ..., description="One row per held week (its meeting's attendance window has closed), plus any week already attended"
    )
    week_count: int
    present_count: int


class EventAttendance(BaseModel):
    event_id: str
    title: Optional[str] = None
    starts_at: Optional[datetime] = None
    timestamp: datetime
    method: AttendanceMethod


class MyAttendanceResponse(BaseModel):
    runs: List[RunAttendance]
    events: List[EventAttendance] = Field(..., description="Events attended, newest first; empty when filtered to one run")
