from fastapi import APIRouter, HTTPException
from schemas.auth.auth import AuthLoginRequest, AuthLoginResponse
from services.auth.auth_service import AuthService
from fastapi import Body

router = APIRouter(prefix="/auth", tags=["Auth"])
service = AuthService()

@router.post("/login", response_model=AuthLoginResponse)
def login(credentials: AuthLoginRequest):
    try:
        result = service.login(credentials)
        return AuthLoginResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.post("/refresh", response_model=AuthLoginResponse)
def refresh(refresh_token: str = Body(..., embed=True)):
    """Exchange a refresh token for a new access token.

    Returns same shape as login, preserving profile_complete flag.
    """
    try:
        result = service.refresh(refresh_token)
        return AuthLoginResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=401, detail=str(e))
