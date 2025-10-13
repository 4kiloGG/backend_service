from typing import List, Optional, Tuple, Dict, Any
from datetime import datetime, timedelta
import base64
import logging
from fastapi import HTTPException
from core.supabase.client import get_supabase_client
from schemas.event import Event, EventCreate, EventUpdate
from services.media import build_media_url
from core.metrics import record_event
import uuid
from utils.uuid_utils import ensure_uuid

logger = logging.getLogger("events")

CURSOR_SEP = "|"

def _encode_cursor(starts_at: str, id_: str) -> str:
    return base64.urlsafe_b64encode(f"{starts_at}{CURSOR_SEP}{id_}".encode()).decode()

def _decode_cursor(cursor: str) -> Tuple[str, str]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        starts_at, id_ = raw.split(CURSOR_SEP, 1)
        return starts_at, id_
    except Exception:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="invalid cursor")

def list_upcoming_events(days: int = 30, limit: int = 50, cursor: Optional[str] = None) -> Dict[str, Any]:
    days = max(1, min(days, 90))
    limit = max(1, min(limit, 100))
    now = datetime.utcnow().isoformat()
    upper = (datetime.utcnow() + timedelta(days=days)).isoformat()
    sb = get_supabase_client()
    query = (
        sb.table("events")
        .select("*")
        .gte("starts_at", now)
        .lt("starts_at", upper)
        .order("starts_at", desc=False)
        .order("id", desc=False)
        .limit(limit + 1)
    )
    if cursor:
        starts_at_val, id_val = _decode_cursor(cursor)
        # naive approach: starts_at >= now and > cursor starts_at OR same starts_at and id > cursor id
        # Supabase lacks compound ordering filter; approximate by greater than starts_at
        query = query.gt("starts_at", starts_at_val)
    resp = query.execute()
    rows = resp.data or []
    items_rows = rows[:limit]
    next_cursor = None
    if len(rows) > limit:
        last = items_rows[-1]
        next_cursor = _encode_cursor(last["starts_at"], last["id"])
    # Enrich with image_url if image_path present
    for row in items_rows:
        if row.get("image_path") and not row.get("image_url"):
            row["image_url"] = build_media_url(row.get("image_path"))
    events = [Event(**r) for r in items_rows]
    record_event("events_upcoming_requests_total")
    record_event("events_upcoming_items_total", len(events))
    return {"items": [e.model_dump() for e in events], "next_cursor": next_cursor}


def get_event(event_id: str) -> Event:
    sb = get_supabase_client()
    resp = (
        sb.table("events")
        .select("*")
        .eq("id", event_id)
        .single()
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="event_not_found")
    row = resp.data
    if row.get("image_path") and not row.get("image_url"):
        row["image_url"] = build_media_url(row.get("image_path"))
    return Event(**row)

def _serialize_dates(data: Dict[str, Any]) -> Dict[str, Any]:
    """Convert datetime objects to ISO strings (UTC) for persistence."""
    out = dict(data)
    for k in ("starts_at", "ends_at"):
        v = out.get(k)
        if isinstance(v, datetime):
            # Ensure naive UTC iso (DB column likely timestamptz; Supabase handles parsing)
            out[k] = v.isoformat()
    return out

def create_event(payload: EventCreate) -> Event:
    sb = get_supabase_client()
    insert_data = _serialize_dates(payload.model_dump())
    # Enforce ends_at >= starts_at if both provided
    try:
        starts = insert_data.get("starts_at")
        ends = insert_data.get("ends_at")
        if starts and ends and isinstance(starts, str) and isinstance(ends, str) and ends < starts:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail="ends_at_before_starts_at")
    except Exception:
        pass
    try:
        resp = sb.table("events").insert(insert_data).execute()
    except Exception as e:
        logger.exception("create_event_failed", extra={"payload_keys": list(insert_data.keys())})
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail="failed_to_create_event")
    row = None
    if isinstance(resp.data, list) and resp.data:
        row = resp.data[0]
    elif isinstance(resp.data, dict) and resp.data:
        row = resp.data
    if not row:
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail="failed_to_create_event")
    record_event("events_create_total")
    if insert_data.get("image_path"):
        record_event("events_create_with_image_total")
    if row.get("image_path") and not row.get("image_url"):
        row["image_url"] = build_media_url(row.get("image_path"))
    return Event(**row)

def update_event(event_id: str, payload: EventUpdate) -> Event:

    sb = get_supabase_client()
    update_data_raw = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not update_data_raw:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="no_fields_to_update")
    update_data_raw["updated_at"] = datetime.utcnow().isoformat()
    update_data = _serialize_dates(update_data_raw)
    # If both starts_at & ends_at present ensure ordering
    starts = update_data.get("starts_at")
    ends = update_data.get("ends_at")
    if starts and ends and isinstance(starts, str) and isinstance(ends, str) and ends < starts:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="ends_at_before_starts_at")
    try:
        resp = sb.table("events").update(update_data).eq("id", event_id).execute()
    except Exception as e:
        logger.exception("update_event_failed", extra={"event_id": event_id, "payload_keys": list(update_data.keys())})
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail="failed_to_update_event")
    rows = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    if not rows:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="event_not_found")
    record_event("events_update_total")
    if update_data.get("image_path"):
        record_event("events_update_with_image_total")
    row = rows[0]
    if row.get("image_path") and not row.get("image_url"):
        row["image_url"] = build_media_url(row.get("image_path"))
    return Event(**row)

def delete_event(event_id: str) -> None:
    """Delete an event by id. No-op if not found returns 404."""

    sb = get_supabase_client()
    try:
        resp = sb.table("events").delete().eq("id", event_id).execute()
    except Exception:
        logger.exception("delete_event_failed", extra={"event_id": str(event_id)})
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail="failed_to_delete_event")
    # Supabase returns deleted rows if RLS allows and match exists
    rows = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    if not rows:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="event_not_found")
    record_event("events_delete_total")
    return None
