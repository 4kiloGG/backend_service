from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from utils.ethiopian_calendar import MAX_EC_YEAR, MIN_EC_YEAR

RunStatus = Literal["open", "closed", "completed"]
DispatchMode = Literal["auto_register_batch", "request_batch", "request_students"]
DispatchChannel = Literal["in_app", "push", "email", "telegram"]
RegistrationRequestStatus = Literal["pending", "accepted", "declined", "cancelled"]


class CourseRun(BaseModel):
    id: str
    course_id: str
    ec_year: int = Field(..., description="Ethiopian-calendar year the run is taught, e.g. 2019")
    batch_year: Optional[int] = Field(
        None, description="The batch (E.C. year its students joined) this run is for; null = open to everyone"
    )
    semester_id: Optional[str] = None
    spans_full_year: bool = False
    starts_on: Optional[date] = None
    ends_on: Optional[date] = None
    extended_until: Optional[date] = None
    status: RunStatus
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class CourseRunCreateRequest(BaseModel):
    ec_year: Optional[int] = Field(
        None, ge=MIN_EC_YEAR, le=MAX_EC_YEAR, description="E.C. year the run is taught; defaults to the current one"
    )
    batch_year: Optional[int] = Field(
        None, ge=MIN_EC_YEAR, le=MAX_EC_YEAR, description="Batch the run is for; omit to open it to everyone"
    )
    semester_id: Optional[str] = None
    spans_full_year: bool = False
    starts_on: Optional[date] = None
    ends_on: Optional[date] = None


class CourseRunStatusUpdate(BaseModel):
    status: Optional[RunStatus] = None
    starts_on: Optional[date] = None
    ends_on: Optional[date] = None
    extended_until: Optional[date] = None

    @model_validator(mode="after")
    def at_least_one_field(self):
        if all(
            v is None
            for v in (self.status, self.starts_on, self.ends_on, self.extended_until)
        ):
            raise ValueError("Provide at least one field to update")
        return self


class CourseRunListResponse(BaseModel):
    items: List[CourseRun]


class RegistrationQRResponse(BaseModel):
    run_id: str
    payload: str = Field(..., description="Text encoded in the QR: run:<run_id>")
    qr_code: str = Field(..., description="Base64-encoded PNG")


class RegistrationRequest(BaseModel):
    run_id: Optional[str] = None
    qr_code: Optional[str] = Field(None, description="Scanned registration QR text: run:<run_id>")

    @model_validator(mode="after")
    def exactly_one(self):
        if bool(self.run_id) == bool(self.qr_code):
            raise ValueError("Provide exactly one of run_id or qr_code")
        return self


class RegistrationResponse(BaseModel):
    run_id: str
    course_id: str
    student_id: str
    enrolled_at: Optional[datetime] = None
    already_registered: bool


class OpenRun(BaseModel):
    id: str
    course_id: str
    course_code: Optional[str] = None
    course_title: Optional[str] = None
    ec_year: int
    batch_year: Optional[int] = None
    semester_id: Optional[str] = None
    starts_on: Optional[date] = None
    ends_on: Optional[date] = None
    extended_until: Optional[date] = None
    can_register: bool = Field(..., description="The run is open to the student's batch")
    registered: bool


class OpenRunListResponse(BaseModel):
    items: List[OpenRun]


# Q29: Per-run dispatch & registration requests

class CourseRunDispatchRequest(BaseModel):
    mode: DispatchMode
    student_ids: Optional[List[str]] = Field(None, description="For request_students: member IDs (GG-...) or database ids")
    channels: List[DispatchChannel] = Field(default_factory=lambda: ["in_app", "push", "email", "telegram"])
    note: Optional[str] = Field(None, max_length=500)


class CourseRunDispatchResponse(BaseModel):
    run_id: str
    mode: DispatchMode
    enrolled_count: int = 0
    invited_count: int = 0
    already_enrolled_count: int = 0
    already_invited_count: int = 0
    skipped_count: int = 0
    channel_summary: Dict[str, Any] = Field(default_factory=dict)


class CourseRegistrationRequestItem(BaseModel):
    id: str
    run_id: str
    course_id: str
    course_title: Optional[str] = None
    ec_year: Optional[int] = None
    batch_year: Optional[int] = None
    student_id: str
    member_id: Optional[str] = None
    student_name: Optional[str] = None
    status: RegistrationRequestStatus
    note: Optional[str] = None
    channels_sent: List[str] = Field(default_factory=list)
    telegram_status: Optional[Literal["queued", "sent", "failed", "skipped"]] = None
    telegram_error: Optional[str] = None
    telegram_sent_at: Optional[datetime] = None
    responded_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class CourseRegistrationRequestListResponse(BaseModel):
    items: List[CourseRegistrationRequestItem]
    telegram_counts: Optional[Dict[str, int]] = None


class RespondRegistrationRequestPayload(BaseModel):
    decision: Literal["accept", "decline"]


class RespondRegistrationRequestResponse(BaseModel):
    request: CourseRegistrationRequestItem
    enrolled: bool
