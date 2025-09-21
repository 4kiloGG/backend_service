from typing import Optional, Union, Any
from pydantic import BaseModel, Field, field_validator
import uuid

class StudentProfile(BaseModel):
    # Supabase may return UUID (str) or integer; store internally as string for consistency.
    id: Optional[str] = Field(None, description="Primary key / identifier of student row (coerced to string)")
    user_id: uuid.UUID
    email: Optional[str] = None
    phone: Optional[str] = None
    academic_year: Optional[str] = None
    department: Optional[str] = None
    role: Optional[str] = None

    @field_validator("id", mode="before")
    @classmethod
    def coerce_id(cls, v: Any):  # type: ignore
        if v is None:
            return v
        return str(v)


class StudentProfileUpdate(BaseModel):
    phone: Optional[str] = Field(None, description="E.164 format recommended")
    academic_year: Optional[str] = None
    department: Optional[str] = None

    def dict_non_null(self):
        return {k: v for k, v in self.model_dump().items() if v is not None}


class ProfileMeResponse(BaseModel):
    profile: StudentProfile
    profile_complete: bool
