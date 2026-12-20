import logging
from fastapi import APIRouter, HTTPException
from schemas.auth.auth import AuthLoginRequest, AuthLoginResponse
from services.auth.auth_service import AuthService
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
        # 403: pending, rejected, disabled, or missing profile
        raise HTTPException(status_code=403, detail=str(e))

    except ValueError as e:
        # 401: invalid or expired refresh token
        raise HTTPException(status_code=401, detail=str(e))

    except RuntimeError as e:
        # 503: unable to verify account status
        logger.warning(
            "auth refresh could not verify account status: %s",
            e,
            exc_info=True,
        )
        raise HTTPException(
            status_code=503,
            detail="Unable to verify account status.",
        )

    except Exception as e:
        # 500: unexpected errors
        logger.exception("auth refresh failed unexpectedly: %s", e)
        raise HTTPException(
            status_code=500,
            detail="Internal server error",
        )
