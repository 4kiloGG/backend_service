from __future__ import annotations

from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

RepeatRequestStatus = Literal["pending", "approved", "rejected", "cancelled"]


class CreateRepeatRequestPayload(BaseModel):
    reason: Optional[str] = Field(None, max_length=1000, description="Optional reason for requesting a repeat year")


class DecideRepeatRequestPayload(BaseModel):
    decision: Literal["approve", "reject"]
    note: Optional[str] = Field(None, max_length=500, description="Optional admin note")
    joined_on: Optional[date] = Field(None, description="Optional joined date when approved (defaults to today)")


class RepeatRequestItem(BaseModel):
    id: str
    student_id: str
    member_id: Optional[str] = None
    student_name: Optional[str] = None
    from_batch_year: int
    to_batch_year: int
    reason: Optional[str] = None
    status: RepeatRequestStatus
    decision_note: Optional[str] = None
    decided_by: Optional[str] = None
    decided_at: Optional[datetime] = None
    created_at: datetime


class RepeatRequestListResponse(BaseModel):
    items: List[RepeatRequestItem]


class DecideRepeatRequestResponse(BaseModel):
    request: RepeatRequestItem
    batch_year: Optional[int] = None
    joined_on: Optional[date] = None
    year_of_study: Optional[int] = None
