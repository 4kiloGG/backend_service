from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from schemas.batch import BatchHistoryListResponse
from schemas.profile import StudentProfileUpdate, ProfileMeResponse, StudentProfile, TelegramLinkResponse
from security.authz import UserContext, get_current_user
from services import telegram_link
from services.batch import list_my_batch_history
from services.profile.profile_service import ProfileService
from utils.jwt import AuthUnavailable, extract_user_id, JWTError

router = APIRouter(prefix="/profile", tags=["Profile"])
service = ProfileService()
_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> str:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Invalid authorization header")
    try:
        return extract_user_id(credentials.credentials)
    except AuthUnavailable:
        raise HTTPException(status_code=503, detail="auth_unavailable")
    except JWTError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.post("/me/telegram/link", response_model=TelegramLinkResponse)
def create_telegram_link(user: UserContext = Depends(get_current_user)):
    """One-time link (15 minutes): open it, press Start, and the bot can message you."""
    return telegram_link.create_link(user.user_id)


@router.delete("/me/telegram", status_code=204)
def unlink_telegram(user: UserContext = Depends(get_current_user)):
    telegram_link.unlink(user.user_id)


@router.get("/me", response_model=ProfileMeResponse)
def get_me(user_id: str = Depends(get_current_user_id)):
    row, complete = service.get_profile(user_id)
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found")
    return ProfileMeResponse(profile=StudentProfile(**row), profile_complete=complete)


@router.get("/me/batch-history", response_model=BatchHistoryListResponse)
def get_my_batch_history(user_id: str = Depends(get_current_user_id)):
    """The calling student's batch change history, newest first."""
    return list_my_batch_history(user_id)


@router.patch("/me", response_model=ProfileMeResponse)
def update_me(payload: StudentProfileUpdate, user_id: str = Depends(get_current_user_id)):
    updates = payload.dict_non_null()
    try:
        row, complete = service.update_profile(user_id, updates)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found")
    return ProfileMeResponse(profile=StudentProfile(**row), profile_complete=complete)


@router.post("/me/photo", response_model=ProfileMeResponse)
def upload_photo(file: UploadFile = File(...), user_id: str = Depends(get_current_user_id)):
    try:
        row, complete = service.set_profile_photo(user_id, file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found")
    return ProfileMeResponse(profile=StudentProfile(**row), profile_complete=complete)


@router.get("/me/photo/signed-url")
def get_profile_photo_signed_url(user_id: str = Depends(get_current_user_id), expires_in: int = 3600):
    """Get a signed URL for the user's profile photo. Useful if bucket is not public."""
    try:
        signed_url = service.get_profile_photo_signed_url(user_id, expires_in)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"url": signed_url, "expires_in": expires_in}