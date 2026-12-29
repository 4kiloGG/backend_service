from __future__ import annotations

from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

BatchChangeReason = Literal["backfill", "initial", "self_selected", "repeat", "admin_correction"]


class BatchHistoryEntry(BaseModel):
    id: str
    student_id: str
    from_batch_year: Optional[int] = None
    to_batch_year: int
    joined_on: Optional[date] = None
    reason: BatchChangeReason
    changed_by: Optional[str] = None
    note: Optional[str] = None
    created_at: datetime


class BatchHistoryListResponse(BaseModel):
    items: List[BatchHistoryEntry]


class AdminApproveUserRequest(BaseModel):
    batch_year: Optional[int] = Field(None, ge=1990, le=2200, description="Confirmed E.C. batch year")
    joined_on: Optional[date] = Field(None, description="Date the student joined (defaults to existing or today)")


class AdminUpdateBatchRequest(BaseModel):
    batch_year: int = Field(..., ge=1990, le=2200, description="Corrected E.C. batch year")
    joined_on: Optional[date] = Field(None, description="Optional updated joined date")
    note: Optional[str] = Field(None, max_length=500, description="Reason or note for the change")


class StudentBatchResponse(BaseModel):
    student_id: str
    batch_year: int
    joined_on: Optional[date] = None
    year_of_study: Optional[int] = None
