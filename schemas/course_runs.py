from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from utils.ethiopian_calendar import MAX_EC_YEAR, MIN_EC_YEAR

RunStatus = Literal["open", "closed", "completed"]


class CourseRun(BaseModel):
    id: str
    course_id: str
    ec_year: int = Field(..., description="Ethiopian-calendar year the run is taught, e.g. 2019")
    batch_year: Optional[int] = Field(
        None, description="The batch (E.C. year its students joined) this run is for; null = open to everyone"
    )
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


class CourseRunStatusUpdate(BaseModel):
    status: RunStatus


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
    can_register: bool = Field(..., description="The run is open to the student's batch")
    registered: bool


class OpenRunListResponse(BaseModel):
    items: List[OpenRun]
