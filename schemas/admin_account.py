"""An account as an admin sees it: role, status and the log of changes."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

Role = Literal["student", "qr-moderator", "course_manager", "admin"]


class AccountReason(BaseModel):
    reason: Optional[str] = Field(None, max_length=300, description="Kept in the log for other admins")


class AccountRoleUpdate(AccountReason):
    role: Role


class AccountChange(BaseModel):
    id: str
    from_role: Optional[str] = None
    to_role: Optional[str] = None
    from_status: str
    to_status: str
    reason: Optional[str] = None
    changed_by_name: Optional[str] = None
    created_at: datetime


class AccountResponse(BaseModel):
    student_id: str
    user_id: str
    full_name: Optional[str] = None
    email: Optional[str] = None
    member_id: Optional[str] = None
    batch_year: Optional[int] = None
    role: Optional[str] = None
    account_status: str
    is_self: bool = Field(..., description="True for the admin's own account, which they can't change")
    changes: List[AccountChange] = Field(default_factory=list, description="Newest first, at most 50")
