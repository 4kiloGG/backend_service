from __future__ import annotations
from pydantic import BaseModel, Field, model_validator
from typing import Optional, List, Literal
from datetime import datetime

AttendanceMethod = Literal['qr', 'manual']

class AttendanceCreateQRRequest(BaseModel):
    qr_code: str = Field(..., description="The scanned QR text")
    student_id: Optional[str] = Field(None, description="Ignored: the student is always the caller. Older app builds send it.")

class AttendanceCreateManualRequest(BaseModel):
    moderator_id: str = Field(..., description="User ID of moderator/admin recording attendance")
    course_id: Optional[str] = Field(None, description="Target course ID (mutually exclusive with event_id)")
    course_offering_id: Optional[str] = Field(None, description="Target course offering ID (mutually exclusive with course_id and event_id)")
    event_id: Optional[str] = Field(None, description="Target event ID (mutually exclusive with course_id)")
    week_id: Optional[str] = Field(None, description="When marking weekly attendance, the course_week.id to associate the record with")
    student_ids: List[str] = Field(..., min_length=1, description="List of student IDs to mark present")

    @model_validator(mode='after')
    def validate_target(self):
        provided = [bool(self.course_id), bool(self.course_offering_id), bool(self.event_id)]
        if provided.count(True) != 1:
            raise ValueError("Provide exactly one of course_id, course_offering_id, or event_id")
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
