from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

FamilyChangeRequestStatus = Literal["pending", "approved", "rejected", "cancelled"]


class CreateFamilyChangeRequestPayload(BaseModel):
    reason: str = Field(..., min_length=1, max_length=1000)


class DecideFamilyChangeRequestPayload(BaseModel):
    decision: Literal["approve", "reject"]
    assigned_family_id: Optional[str] = None
    note: Optional[str] = Field(None, max_length=500)


class FamilyChangeRequestItem(BaseModel):
    id: str
    student_id: str
    member_id: Optional[str] = None
    student_name: Optional[str] = None
    current_family_id: Optional[str] = None
    current_family_code: Optional[str] = None
    current_family_name: Optional[str] = None
    assigned_family_id: Optional[str] = None
    assigned_family_code: Optional[str] = None
    assigned_family_name: Optional[str] = None
    reason: str
    status: FamilyChangeRequestStatus
    decision_note: Optional[str] = None
    decided_by: Optional[str] = None
    decided_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    current_family_role: Optional[str] = Field(None, description="The student's role in their current family while the request waits")
    warnings: List[str] = Field(
        default_factory=list,
        description="e.g. family_left_without_father: approving leaves the current family without that leader",
    )


class FamilyChangeRequestListResponse(BaseModel):
    items: List[FamilyChangeRequestItem]
