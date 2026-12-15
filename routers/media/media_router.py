from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query
from pydantic import BaseModel
from security.authz import require_role
from services.media import validate_mime, build_media_url, ensure_media_bucket
from core.supabase.client import get_supabase_client
from core.config import get_settings
from core.metrics import record_event
import uuid, os
import traceback
import logging

logger = logging.getLogger("media")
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
        raise HTTPException(status_code=500, detail="upload_failed")
    public_url = build_media_url(relative_path)
    record_event("media_upload_success_total")
    return UploadResponse(path=relative_path, url=public_url, content_type=content_type, size=size, entity=entity, entity_id=entity_id)


MAX_FOLDER_DEPTH = 4
# Supabase storage list() returns at most this many entries per call.
STORAGE_PAGE_SIZE = 1000


class MediaListItem(BaseModel):
    path: str
    url: str | None
    content_type: str | None = None
    size: int | None = None

class MediaListResponse(BaseModel):
    items: list[MediaListItem]
    next_cursor: str | None = None


def _list_folder(sb, bucket: str, folder: str) -> list:
    """Return every entry in one storage folder, paging past Supabase's 1k cap."""
    entries: list = []
    seen: set[str] = set()
    offset = 0
    while True:
        page = sb.storage.from_(bucket).list(
            path=folder,
            options={
                "limit": STORAGE_PAGE_SIZE,
                "offset": offset,
                "sortBy": {"column": "name", "order": "asc"},
            },
        ) or []
        new_entries = [e for e in page if (e.get("name") or "") not in seen]
        for entry in new_entries:
            seen.add((entry.get("name") or ""))
        entries.extend(new_entries)
        # Stop on a short page, or if a backend ignores offset and repeats names.
        if len(page) < STORAGE_PAGE_SIZE or not new_entries:
            return entries
        offset += len(page)


def _collect_media(sb, bucket: str, folder: str, out: list[MediaListItem], depth: int = 0) -> None:
    """Walk storage folders under `folder` and fill `out` with file entries."""
    if depth > MAX_FOLDER_DEPTH:
        return
    entries = _list_folder(sb, bucket, folder)
    for entry in entries:
        name = (entry.get("name") or "").strip("/")
        if not name:
            continue
        path = f"{folder}/{name}" if folder else name
        metadata = entry.get("metadata") or {}
        if metadata or entry.get("id"):
            out.append(MediaListItem(
                path=path,
                url=build_media_url(path),
                content_type=metadata.get("mimetype"),
                size=metadata.get("size"),
            ))
        else:
            _collect_media(sb, bucket, path, out, depth + 1)

@router.get("/list", response_model=MediaListResponse, dependencies=[Depends(require_role("admin"))])
def list_media(
    entity: str = Query(..., pattern="^(announcement|event|course)$"),
    entity_id: str | None = Query(None, description="Filter to specific logical entity id"),
    cursor: str | None = Query(None, description="Path cursor for pagination (lexicographic)"),
    limit: int = Query(50, le=200),
):
    settings = get_settings()
    bucket = settings.media_bucket
    ensure_media_bucket()
    prefix = f"{entity}s"
    if entity_id:
        prefix += f"/{entity_id}"
    sb = get_supabase_client()
    # Supabase storage list is shallow (one folder per call), so walk the folders under the prefix.
    items: list[MediaListItem] = []
    try:
        _collect_media(sb, bucket, prefix, items)
    except Exception:
        record_event("media_list_error_total")
        logger.exception("media_list_failed", extra={"extra": {"entity": entity, "prefix": prefix}})
        raise HTTPException(status_code=500, detail="media_list_failed")
    if cursor:
        items = [i for i in items if i.path > cursor]
    items.sort(key=lambda i: i.path)
    page = items[:limit]
    next_cursor = page[-1].path if len(items) > limit else None
    return MediaListResponse(items=page, next_cursor=next_cursor)
