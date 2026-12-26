from datetime import date, datetime
from typing import Optional, Any, Literal
from pydantic import BaseModel, Field, field_validator, model_validator

GenderLiteral = Literal["male", "female", "other"]
LanguageLiteral = Literal["english", "amharic", "oromiffa", "tigrigna"]

class StudentProfile(BaseModel):
    # Supabase may return UUID (str) or integer; store internally as string for consistency.
    id: Optional[str] = Field(None, description="Primary key / identifier of student row (coerced to string)")
    user_id: str
    member_id: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    academic_year: Optional[str] = None
    batch_year: Optional[int] = None
    joined_on: Optional[date] = None
    year_of_study: Optional[int] = None
    account_verified: Optional[str] = None
    graduated_at: Optional[datetime] = None
    graduated_ec_year: Optional[int] = None
    department: Optional[str] = None
    role: Optional[str] = None
    gender: Optional[GenderLiteral] = None
    language: Optional[LanguageLiteral] = None
    profile_image_path: Optional[str] = None
    profile_image_url: Optional[str] = None
    telegram_username: Optional[str] = None
    telegram_linked: bool = False

    @model_validator(mode="before")
    @classmethod
    def _telegram_linked(cls, data: Any):  # type: ignore
        if isinstance(data, dict) and "telegram_linked" not in data:
            data = {**data, "telegram_linked": bool(data.get("telegram_chat_id"))}
        return data

    @field_validator("id", mode="before")
    @classmethod
    def coerce_id(cls, v: Any):  # type: ignore
        if v is None:
            return v
        return str(v)


class StudentProfileUpdate(BaseModel):
    first_name: Optional[str] = Field(None, min_length=1, max_length=100, description="First name")
    last_name: Optional[str] = Field(None, min_length=1, max_length=100, description="Last name")
    phone: Optional[str] = Field(None, description="E.164 format recommended")
    academic_year: Optional[str] = None
    batch_year: Optional[int] = Field(None, ge=1990, le=2200, description="Ethiopian-calendar batch year (set once if empty)")
    department: Optional[str] = None
    gender: Optional[GenderLiteral] = None
    language: Optional[LanguageLiteral] = None
    profile_image_path: Optional[str] = None
    telegram_username: Optional[str] = None

    def dict_non_null(self):
        return {k: v for k, v in self.model_dump().items() if v is not None}


class ProfileMeResponse(BaseModel):
    profile: StudentProfile
    profile_complete: bool


class TelegramLinkResponse(BaseModel):
    url: str
    expires_at: datetime
