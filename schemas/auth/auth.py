from typing import Annotated

from pydantic import BaseModel, BeforeValidator, EmailStr, Field
from schemas.registration.account import AccountStatus

class AuthLoginRequest(BaseModel):
    email: EmailStr
    password: str

class AuthLoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user_id: str
    role: str
    profile_complete: bool = False
    account_status: AccountStatus = AccountStatus.ACTIVE


def _typed_email(value):
    return value.strip().lower() if isinstance(value, str) else value


def _typed_code(value):
    return "".join(value.split()) if isinstance(value, str) else value


TypedEmail = Annotated[EmailStr, BeforeValidator(_typed_email)]


class PasswordResetRequest(BaseModel):
    email: TypedEmail


class PasswordResetConfirmRequest(BaseModel):
    email: TypedEmail
    code: Annotated[str, BeforeValidator(_typed_code)] = Field(pattern=r"^\d{6,10}$", description="The code from the email")
    new_password: str = Field(min_length=6, max_length=72)


class PasswordResetResponse(BaseModel):
    message: str
