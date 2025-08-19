from fastapi import APIRouter, HTTPException
from schemas.auth.auth import AuthLoginRequest, AuthLoginResponse
from services.auth.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Auth"])
service = AuthService()

@router.post("/login", response_model=AuthLoginResponse)
def login(credentials: AuthLoginRequest):
    try:
        result = service.login(credentials)
        return AuthLoginResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=401, detail=str(e))
