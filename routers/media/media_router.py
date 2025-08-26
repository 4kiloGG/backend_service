from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query
from pydantic import BaseModel
from security.authz import require_role
from services.media import validate_mime, build_media_url, ensure_media_bucket
from core.supabase.client import get_supabase_client
from core.config import get_settings
from core.metrics import inc
import uuid, os
import traceback

router = APIRouter(prefix="/media", tags=["Media"])

class UploadResponse(BaseModel):
    path: str
    url: str | None
    content_type: str
    size: int
    entity: str
    entity_id: str

@router.post("/upload", response_model=UploadResponse, dependencies=[Depends(require_role("admin"))])
async def upload_media(
    entity: str = Query("announcement", pattern="^(announcement|event)$"),
    entity_id: str | None = Query(None),
    file: UploadFile = File(...),
):
    # Validate mime first, then read and size-check
    content_type = file.content_type or "image/jpeg"
    validate_mime(content_type)
    settings = get_settings()
    bucket = settings.media_bucket
    data = await file.read()
    size = len(data)
    if size == 0:
        raise HTTPException(status_code=400, detail="empty_file")
    if size > 6_000_000:  # 6MB guard – adjusted per request
        raise HTTPException(status_code=400, detail="file_too_large")
    # Secondary validation using imghdr (best-effort)
    # (Optional) TODO: add Pillow-based validation if needed. For now we trust MIME and size guard.
    ensure_media_bucket()
    entity_id = entity_id or str(uuid.uuid4())
    # Consistent plural folder (announcements/, events/) matching DB tables for clarity
    plural_folder = f"{entity}s"
    ext_map = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    ext = ext_map.get(content_type, ".jpg")
    file_id = uuid.uuid4().hex + ext
    relative_path = f"{plural_folder}/{entity_id}/{file_id}"
    sb = get_supabase_client()
    try:
        sb.storage.from_(bucket).upload(
            path=relative_path,
            file=data,
            file_options={
                "content-type": content_type,
                "cache-control": "public, max-age=31536000, immutable",
                "upsert": False,
            },
        )
    except Exception as e:
        inc("media_upload_error_total")
        # Provide structured error while hiding internals
        print(
            f"[media_upload_error] entity={entity} entity_id={entity_id} path={relative_path} size={size} err={e}\n" +
            ''.join(traceback.format_exception_only(type(e), e))
        )
        raise HTTPException(status_code=500, detail="upload_failed")
    public_url = build_media_url(relative_path)
    inc("media_upload_success_total")
    return UploadResponse(path=relative_path, url=public_url, content_type=content_type, size=size, entity=entity, entity_id=entity_id)
