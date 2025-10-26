from pydantic import BaseModel, EmailStr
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
