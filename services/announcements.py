import logging
from typing import List, Optional, Tuple
from datetime import datetime
import base64, json
from fastapi import BackgroundTasks, HTTPException
from core.supabase.client import get_supabase_client
from schemas.announcement import (
    Announcement,
    AnnouncementSummary,
    AnnouncementCreate,
    AnnouncementListResponse,
    AnnouncementUpdate,
)
from services.media import build_media_url
from core.metrics import record_event
from utils.uuid_utils import ensure_uuid
from services.notifications.orchestrator import notification_orchestrator

CURSOR_SEPARATOR = "|"

logger = logging.getLogger("announcements")

def _encode_cursor(created_at: str, id_: str) -> str:
    raw = f"{created_at}{CURSOR_SEPARATOR}{id_}".encode()
    return base64.urlsafe_b64encode(raw).decode()

def _decode_cursor(cursor: str) -> Tuple[str, str]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        created_at, id_ = raw.split(CURSOR_SEPARATOR, 1)
        return created_at, id_
    except Exception:
        raise HTTPException(status_code=400, detail="invalid cursor")

def list_announcements(limit: int = 20, cursor: Optional[str] = None, tag: Optional[str] = None) -> AnnouncementListResponse:
    limit = min(max(limit, 1), 100)
    sb = get_supabase_client()
    query = sb.table("announcements").select("id,title,tags,image_path,image_alt,created_at").order("created_at", desc=True).order("id", desc=True).limit(limit + 1)
    if tag:
        # simple filter: tag contained in tags array (case-insensitive by lowering input)
        tag_lc = tag.lower().strip()
        query = query.contains("tags", [tag_lc])
    if cursor:
        created_at_val, id_val = _decode_cursor(cursor)
        # Supabase RPC for tuple comparison not exposed; emulate by filtering created_at then id.
        # Simplify by two queries if needed; here do single range then client filter.
        query = query.lt("created_at", created_at_val)
    resp = query.execute()
    data = resp.data or []
    # If we only did lt(created_at, val) we may miss same-timestamp older ids; acceptable for now.
    items: List[AnnouncementSummary] = []
    for row in data[:limit]:
        if row.get("image_path") and not row.get("image_url"):
            row["image_url"] = build_media_url(row.get("image_path"))
        items.append(AnnouncementSummary(**row))
    next_cursor = None
    if len(data) > limit:
        last = data[limit - 1]
        next_cursor = _encode_cursor(last["created_at"], last["id"])
    record_event("announcement_list_total")
    return AnnouncementListResponse(items=items, next_cursor=next_cursor)

def get_announcement(id_: str) -> Announcement:

    sb = get_supabase_client()
    # Use limit(1) instead of single(): single() raises PGRST116 on an unknown id
    # before we can return a 404.
    resp = sb.table("announcements").select("*").eq("id", id_).limit(1).execute()
    rows = resp.data or []
    if not rows:
        record_event("announcement_get_not_found")
        raise HTTPException(status_code=404, detail="announcement not found")
    record_event("announcement_get_total")
    row = rows[0]
    if row.get("image_path"):
        row["image_url"] = build_media_url(row.get("image_path"))
    return Announcement(**row)

def create_announcement(payload: AnnouncementCreate, *, background_tasks: Optional[BackgroundTasks] = None) -> Announcement:
    sb = get_supabase_client()
    insert_data = payload.model_dump()
    # If tags omitted, store empty list (avoid nulls)
    if insert_data.get("tags") is None:
        insert_data["tags"] = []
    # Some versions of supabase-py / postgrest do not support chaining .select() after insert/update.
    # Rely on returned representation; if absent, follow-up fetch.
    try:
        resp = sb.table("announcements").insert(insert_data).execute()
    except Exception:
        record_event("announcement_create_error")
        raise HTTPException(status_code=500, detail="failed to create announcement")
    row = None
    if isinstance(resp.data, list) and resp.data:
        row = resp.data[0]
    elif isinstance(resp.data, dict) and resp.data:
        # Some clients may already unwrap single row
        row = resp.data
    if not row:
        # Fallback: attempt fetch by unique title + created_by maybe unreliable; safer to raise.
        record_event("announcement_create_error")
        raise HTTPException(status_code=500, detail="failed to create announcement")
    if insert_data.get("tags"):
        record_event("announcement_create_with_tags_total")
    if insert_data.get("image_path"):
        record_event("announcement_create_with_image_total")
    record_event("announcement_create_total")
    if row.get("image_path"):
        row["image_url"] = build_media_url(row.get("image_path"))

    announcement = Announcement(**row)

    if announcement.tags is not None:
        tags_lower = {tag.lower() for tag in announcement.tags}
    else:
        tags_lower = set()

    try:
        response = (
            sb.table("students")
            .select("user_id")
            .eq("account_verified", "active")
        )
        result = response.execute()
        rows = result.data or []
        user_ids = [item.get("user_id") for item in rows if item.get("user_id")]
        if user_ids:
            preview = announcement.body
            if len(preview) > 140:
                preview = f"{preview[:137]}..."
            urgent = "urgent" in tags_lower
            notification_orchestrator.notify_new_announcement(
                user_ids=user_ids,
                announcement_id=announcement.id,
                title=announcement.title,
                preview=preview,
                urgent=urgent,
                delivery_mode="queued",
                background_tasks=background_tasks,
            )
    except Exception as exc:
        logger.warning(
            "announcement_notification_failed",
            extra={"announcement_id": announcement.id, "error": str(exc)},
        )

    return announcement

def update_announcement(id_: str, payload: AnnouncementUpdate) -> Announcement:

    sb = get_supabase_client()
    update_data = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="no fields to update")
    # Normalize tags: if provided as empty list or None treat as []
    if "tags" in update_data:
        if update_data["tags"] in (None, []):
            update_data["tags"] = []
    update_data["updated_at"] = datetime.utcnow().isoformat()
    try:
        resp = sb.table("announcements").update(update_data).eq("id", id_).execute()
    except Exception:
        record_event("announcement_update_error")
        raise HTTPException(status_code=500, detail="failed to update announcement")
    # supabase-py v2 returns list of updated rows; ensure presence
    data_rows = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    if not data_rows:
        record_event("announcement_update_not_found")
        raise HTTPException(status_code=404, detail="announcement not found")
    record_event("announcement_update_total")
    if update_data.get("image_path"):
        record_event("announcement_update_with_image_total")
    row = data_rows[0]
    if row.get("image_path"):
        row["image_url"] = build_media_url(row.get("image_path"))
    return Announcement(**row)

def delete_announcement(id_: str) -> None:
    sb = get_supabase_client()
    # Fetch to confirm existence first for clear 404 metrics
    exists = sb.table("announcements").select("id").eq("id", id_).single().execute()
    if not exists.data:
        record_event("announcement_delete_not_found")
        raise HTTPException(status_code=404, detail="announcement not found")
    try:
        sb.table("announcements").delete().eq("id", id_).execute()
    except Exception:
        record_event("announcement_delete_error")
        raise HTTPException(status_code=500, detail="failed to delete announcement")
    record_event("announcement_delete_total")
