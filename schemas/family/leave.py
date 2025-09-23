from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
import uuid

class LeaveRequest(BaseModel):
    id: uuid.UUID
    family_id: uuid.UUID
    member_id: uuid.UUID
    student_id: uuid.UUID
    requested_by: str
    requested_at: datetime
    description: Optional[str] = None
    father_approved: bool = False
    mother_approved: bool = False
    admin_approved: bool = False
    resolved_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None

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
