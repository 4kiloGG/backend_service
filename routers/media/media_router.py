from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query
from pydantic import BaseModel, Field
from security.authz import require_role
from services.media import validate_mime, build_media_url
from core.supabase.client import get_supabase_client
from core.config import get_settings
from core.metrics import inc
import uuid, datetime, os

router = APIRouter(prefix="/media", tags=["Media"])

class UploadResponse(BaseModel):
    path: str
    url: str | None
    content_type: str
    size: int

@router.post("/upload", response_model=UploadResponse, dependencies=[Depends(require_role("admin"))])
async def upload_media(
    entity: str = Query("announcement", pattern="^(announcement|event)$"),
    entity_id: str | None = Query(None),
    file: UploadFile = File(...),
):
    # Validate
    validate_mime(file.content_type or "")
    if file.size and file.size > 1_500_000:  # ~1.5MB guard
        raise HTTPException(status_code=400, detail="file_too_large")
    entity_id = entity_id or str(uuid.uuid4())
    ext_map = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    ext = ext_map.get(file.content_type or "image/jpeg", ".jpg")
    file_id = uuid.uuid4().hex + ext
    relative_path = f"{entity}s/{entity_id}/{file_id}"
    sb = get_supabase_client()
    settings = get_settings()
    bucket = settings.media_bucket
    data = await file.read()
    # Ensure bucket exists (idempotent): supabase-py create_bucket will error if exists; wrap try/except
    try:
        sb.storage.create_bucket(bucket, public=True)
    except Exception:
        pass
    try:
        # Upload (if object exists, path collision extremely unlikely; could add upsert semantics if SDK supports)
        res = sb.storage.from_(bucket).upload(relative_path, data, file_options={"content-type": file.content_type})
    except Exception:
        inc("media_upload_error_total")
        raise HTTPException(status_code=500, detail="upload_failed")
    public_url = build_media_url(relative_path)
    size = len(data)
    inc("media_upload_success_total")
    return UploadResponse(path=relative_path, url=public_url, content_type=file.content_type or "image/jpeg", size=size)
