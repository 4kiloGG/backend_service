from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
import uuid

class LeaveRequest(BaseModel):
    id: str
    family_id: str
    member_id: str
    student_id: str
    student_name: Optional[str] = Field(default=None, description="Filled in on the list, so a decision is never made on an id alone")
    student_member_id: Optional[str] = Field(default=None, description="The student's GG-... ID; member_id is the family membership")
    family_name: Optional[str] = Field(default=None, description="The family's name, or its code when it has no name")
    requested_by: str
    requested_at: datetime
    description: Optional[str] = None
    father_approved: bool = False
    mother_approved: bool = False
    father_answered_at: Optional[datetime] = Field(default=None, description="When the father answered; empty means no answer yet")
    mother_answered_at: Optional[datetime] = Field(default=None, description="When the mother answered; empty means no answer yet")
    admin_approved: bool = False
    overrode_leaders: bool = Field(default=False, description="The admin approved although a leader answered no")
    resolved_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    warnings: List[str] = Field(
        default_factory=list,
        description="e.g. family_left_without_father: approving leaves the family without that leader",
    )

class CreateLeaveRequestRequest(BaseModel):
    description: Optional[str] = None

class CreateLeaveRequestResponse(BaseModel):
    request: LeaveRequest

class LeaveRequestsListResponse(BaseModel):
    items: List[LeaveRequest]

class AdminDecideLeaveRequestRequest(BaseModel):
    father_approved: Optional[bool] = None
    mother_approved: Optional[bool] = None
    admin_approved: Optional[bool] = None

class AdminDecideLeaveRequestResponse(BaseModel):
    request: LeaveRequest

class LeaderApproveLeaveRequestRequest(BaseModel):
    approve: bool = True

class LeaderApproveLeaveRequestResponse(BaseModel):
    request: LeaveRequest
