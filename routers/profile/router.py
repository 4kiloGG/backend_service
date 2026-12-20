from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from schemas.profile import StudentProfileUpdate, ProfileMeResponse, StudentProfile
from services.profile.profile_service import ProfileService
from utils.jwt import extract_user_id, JWTError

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
    except JWTError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.get("/me", response_model=ProfileMeResponse)
def get_me(user_id: str = Depends(get_current_user_id)):
    row, complete = service.get_profile(user_id)
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found")
    return ProfileMeResponse(profile=StudentProfile(**row), profile_complete=complete)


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
async def upload_photo(file: UploadFile = File(...), user_id: str = Depends(get_current_user_id)):
    try:
        row, complete = await service.set_profile_photo(user_id, file)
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