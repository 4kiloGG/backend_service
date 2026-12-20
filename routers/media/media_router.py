from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query
from pydantic import BaseModel
from security.authz import require_role
from services.media import validate_mime, build_media_url, ensure_media_bucket
from core.supabase.client import get_supabase_client
from core.config import get_settings
from core.metrics import record_event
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
    entity: str = Query("announcement", pattern="^(announcement|event|course)$"),
    entity_id: str | None = Query(None),
    file: UploadFile = File(...),
):
    # Validate mime first, then read and size-check
    content_type = file.content_type or "image/jpeg"
    allow_audio = entity == "course"
    validate_mime(content_type, allow_audio=allow_audio)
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
    plural_folder = f"{entity}s"  # announcements, events, courses
    ext_map = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
               "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/aac": ".aac", "audio/wav": ".wav",
               "audio/x-wav": ".wav", "audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a"}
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
        record_event("media_upload_error_total")
        # Provide structured error while hiding internals
        print(
            f"[media_upload_error] entity={entity} entity_id={entity_id} path={relative_path} size={size} err={e}\n" +
            ''.join(traceback.format_exception_only(type(e), e))
        )
        raise HTTPException(status_code=502, detail="storage_unavailable")
    public_url = build_media_url(relative_path)
    record_event("media_upload_success_total")
    return UploadResponse(path=relative_path, url=public_url, content_type=content_type, size=size, entity=entity, entity_id=entity_id)


class MediaListItem(BaseModel):
    path: str
    url: str | None
    content_type: str | None = None
    size: int | None = None

class MediaListResponse(BaseModel):
    items: list[MediaListItem]
    next_cursor: str | None = None

@router.get("/list", response_model=MediaListResponse, dependencies=[Depends(require_role("admin"))])
def list_media(
    entity: str = Query(..., pattern="^(announcement|event|course)$"),
    entity_id: str | None = Query(None, description="Filter to specific logical entity id"),
    cursor: str | None = Query(None, description="Path cursor for pagination (lexicographic)"),
    limit: int = Query(50, le=200),
):
    settings = get_settings()
    ensure_media_bucket()
    folder = f"{entity}s/{entity_id}" if entity_id else f"{entity}s"
    storage = get_supabase_client().storage.from_(settings.media_bucket)
    # Files live at <entity>s/<entity id>/<file>. Storage lists one level at a time, and
    # folders come back with no id and no metadata, so walk at most two levels.
    items: list[MediaListItem] = []

    def collect(path: str, depth: int) -> None:
        for entry in storage.list(path, {"limit": 1000}) or []:
            name = entry.get("name")
            if not name:
                continue
            full = f"{path}/{name}"
            if entry.get("id") is None:
                if depth > 0:
                    collect(full, depth - 1)
                continue
            if cursor and full <= cursor:
                continue
            meta = entry.get("metadata") or {}
            items.append(MediaListItem(path=full, url=build_media_url(full), content_type=meta.get("mimetype"), size=meta.get("size")))

    collect(folder, 0 if entity_id else 1)
    items.sort(key=lambda i: i.path)
    page = items[:limit]
    next_cursor = page[-1].path if len(items) > limit else None
    return MediaListResponse(items=page, next_cursor=next_cursor)
