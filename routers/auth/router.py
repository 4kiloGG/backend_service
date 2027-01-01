import logging
from fastapi import APIRouter, HTTPException
from schemas.auth.auth import AuthLoginRequest, AuthLoginResponse
from services.auth.auth_service import AuthService
from utils.jwt import AuthUnavailable
from fastapi import Body

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Auth"])
service = AuthService()

@router.post("/login", response_model=AuthLoginResponse)
def login(credentials: AuthLoginRequest):
    try:
        result = service.login(credentials)
        return AuthLoginResponse(**result)
    except PermissionError as e:
        # 403 Forbidden for email not verified, pending, rejected, disabled
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        # 401 Unauthorized for invalid credentials
        raise HTTPException(status_code=401, detail=str(e))
    except AuthUnavailable as e:
        logger.warning("login: Supabase did not answer: %s", e.__cause__)
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        # 500 for unexpected errors
        logger.exception("login failed unexpectedly: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/refresh", response_model=AuthLoginResponse)
def refresh(refresh_token: str = Body(..., embed=True)):
    """Exchange a refresh token for a new access token.

    Returns same shape as login, preserving profile_complete flag.
    """
    try:
        result = service.refresh(refresh_token)
        return AuthLoginResponse(**result)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except RuntimeError as e:
        logger.warning("auth refresh could not verify account status: %s", e, exc_info=True)
        raise HTTPException(status_code=503, detail="Unable to verify account status.")
    except Exception as e:
        logger.exception("auth refresh failed unexpectedly: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")
