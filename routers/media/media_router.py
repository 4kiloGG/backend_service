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
    # Validate mime first, then read and size-check
    content_type = file.content_type or "image/jpeg"
    validate_mime(content_type)
    sb = get_supabase_client()
    settings = get_settings()
    bucket = settings.media_bucket
    data = await file.read()
    size = len(data)
    if size > 1_500_000:  # ~1.5MB guard
        raise HTTPException(status_code=400, detail="file_too_large")
    entity_id = entity_id or str(uuid.uuid4())
    ext_map = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    ext = ext_map.get(content_type, ".jpg")
    file_id = uuid.uuid4().hex + ext
    relative_path = f"{entity}s/{entity_id}/{file_id}"
    # Ensure bucket exists (idempotent): supabase-py create_bucket will error if exists; wrap try/except
    try:
        sb.storage.create_bucket(bucket, public=True)
    except Exception:
        pass
    try:
        # Correct supabase-py v2 signature uses keyword args (path=, file=). Using keywords avoids order mismatch.
        sb.storage.from_(bucket).upload(path=relative_path, file=data, file_options={"content-type": content_type})
    except Exception as e:
        # Optional: add debug log (avoid leaking secrets)
        print(f"[media_upload_error] path={relative_path} err={e}")
        inc("media_upload_error_total")
        raise HTTPException(status_code=500, detail="upload_failed")
    public_url = build_media_url(relative_path)
    inc("media_upload_success_total")
    return UploadResponse(path=relative_path, url=public_url, content_type=file.content_type or "image/jpeg", size=size)
