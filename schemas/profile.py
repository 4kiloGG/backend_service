from typing import Optional
from pydantic import BaseModel, Field


class StudentProfile(BaseModel):
    # Supabase may return UUID (str) or integer depending on table definition; allow either.
    id: Optional[str] = Field(None, description="Primary key / identifier of student row (UUID or int as string)")
    user_id: str
    email: Optional[str] = None
    phone: Optional[str] = None
    academic_year: Optional[str] = None
    department: Optional[str] = None
    role: Optional[str] = None


class StudentProfileUpdate(BaseModel):
    phone: Optional[str] = Field(None, description="E.164 format recommended")
    academic_year: Optional[str] = None
    department: Optional[str] = None

    def dict_non_null(self):
        return {k: v for k, v in self.model_dump().items() if v is not None}


class ProfileMeResponse(BaseModel):
    profile: StudentProfile
    profile_complete: bool
