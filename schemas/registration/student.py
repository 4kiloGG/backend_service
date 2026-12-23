from datetime import date
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from typing import Optional, Union
from schemas.registration.account import AccountStatus

class StudentRegistrationRequest(BaseModel):
    """Incoming registration payload.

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


class StudentRegistrationResponse(BaseModel):
    id: str
    status: AccountStatus
    message: str
