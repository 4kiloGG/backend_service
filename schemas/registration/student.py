from datetime import date
from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator
from typing import Optional, Union
from schemas.registration.account import AccountStatus


def is_aau_email(email: str) -> bool:
    """Accept only Addis Ababa University emails (@aau.edu.et or *.aau.edu.et)."""
    parts = str(email).strip().lower().rsplit("@", 1)
    if len(parts) != 2 or not parts[0]:
        return False
    domain = parts[1]
    return domain == "aau.edu.et" or domain.endswith(".aau.edu.et")


class StudentProfileFields(BaseModel):
    """Fields for a new student account, shared by self-registration and admin creation.

    NOTE: The original implementation used the field name 'year'. The database
    schema (students table) uses 'academic_year'. To avoid PostgREST errors
    (PGRST204: unknown column 'year') we expose 'academic_year' while accepting
    legacy clients sending 'year' via an alias. We also accept either int or str
    and normalize later.
    """

    model_config = ConfigDict(populate_by_name=True)

    first_name: str = Field(..., examples=["John"])
    last_name: str = Field(..., examples=["Doe"])
    email: EmailStr
    password: str
    phone: Optional[str] = Field(None, examples=["+251912345678"])
    department: Optional[str] = Field(None, examples=["Computer Science"])
    academic_year: Optional[Union[int, str]] = Field(
        None, alias="year", examples=["2"], description="Academic year (accepts int or str)"
    )
    batch_year: Optional[int] = Field(
        None, ge=1990, le=2200, description="Ethiopian-calendar year the student joined"
    )
    joined_on: Optional[date] = Field(
        None, description="Date the student joined (defaults to today)"
    )

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value



class StudentRegistrationRequest(StudentProfileFields):
    """Self-registration: only Addis Ababa University students may sign up themselves."""

    @field_validator("email")
    @classmethod
    def _require_aau_email(cls, value: str) -> str:
        normalized = str(value).strip().lower()
        if not is_aau_email(normalized):
            raise ValueError("Registration requires an AAU email address ending with aau.edu.et")
        return normalized


class AdminStudentCreateRequest(StudentProfileFields):
    """Admin-created student: any email; the account is active straight away."""


class AdminStudentCreateResponse(BaseModel):
    id: str
    student_id: str
    status: AccountStatus


class StudentRegistrationResponse(BaseModel):
    id: str
    status: AccountStatus
    message: str
