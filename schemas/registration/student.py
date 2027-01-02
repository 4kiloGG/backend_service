import re
from datetime import date
from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator
from typing import Optional, Union
from schemas.registration.account import AccountStatus


# The address AAU gives a student, built from the name and the ID number UGR/1234/16.
_STUDENT_EMAIL = re.compile(r"[a-z][a-z0-9._'-]*\.ugr-[0-9]{3,5}-[0-9]{2}@aau\.edu\.et")
STUDENT_EMAIL_ERROR = "Use your AAU student email, like name.ugr-1234-16@aau.edu.et"


def is_student_email(email: str) -> bool:
    return _STUDENT_EMAIL.fullmatch(str(email).strip().lower()) is not None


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
    """Self-registration: only with the email AAU gives its students."""

    @field_validator("email")
    @classmethod
    def _require_student_email(cls, value: str) -> str:
        normalized = str(value).strip().lower()
        if not is_student_email(normalized):
            raise ValueError(STUDENT_EMAIL_ERROR)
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
