import re
from core import clock
from typing import Any, Dict, List, Literal, Optional
from datetime import datetime, timedelta, timezone
import logging
from fastapi import BackgroundTasks, HTTPException
from postgrest.exceptions import APIError
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all, read_all_in
from schemas.event import (
    DEFAULT_REMINDER_OFFSETS_MINUTES,
    Event,
    EventAttendee,
    EventAttendeesResponse,
    EventCreate,
    EventListResponse,
    EventReminderDispatchedItem,
    EventRemindersRunResponse,
    EventType,
    EventTypeCreate,
    EventTypeListResponse,
    EventTypeUpdate,
    EventUpdate,
    QR_OPENS_BEFORE_START,
    _as_datetime,
    event_times_error,
    stored_event_times,
)
from services.media import build_media_url
from core.metrics import record_event
import uuid
from utils.uuid_utils import ensure_uuid
from utils.cursor import (
    apply_cursor,
    decode_timestamp_cursor,
    encode_timestamp_cursor,
)
from utils.ethiopian_calendar import ethiopian_year, student_batch_year
from services.notifications.orchestrator import notification_orchestrator
from services.notifications.recipients import active_user_ids

logger = logging.getLogger("events")

def _format_time_until(delta: timedelta) -> str:
    days = delta.days
    if days > 1:
        return f"in {days} days"
    if days == 1:
        return "in 1 day"
    hours = delta.seconds // 3600
    if hours >= 1:
        return f"in {hours} hour{'s' if hours != 1 else ''}"
    minutes = (delta.seconds % 3600) // 60
    if minutes >= 1:
        return f"in {minutes} minute{'s' if minutes != 1 else ''}"
    return "soon"


def _format_time_description(delta: timedelta) -> str:
    if delta >= timedelta(0):
        return _format_time_until(delta)

    past = abs(delta)
    days = past.days
    if days > 1:
        return f"{days} days ago"
    if days == 1:
        return "1 day ago"
    hours = past.seconds // 3600
    if hours >= 1:
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    minutes = (past.seconds % 3600) // 60
    if minutes >= 1:
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    return "just now"


def _queue_event_notifications(
    event: Event,
    sb,
    *,
    background_tasks: Optional[BackgroundTasks] = None,
) -> None:
    starts_at = event.starts_at
    if starts_at.tzinfo is not None:
        starts_at_utc = starts_at.astimezone(timezone.utc)
    else:
        starts_at_utc = starts_at.replace(tzinfo=timezone.utc)

    now_utc = clock.now()
    horizon = timedelta(days=7)
    tolerance = timedelta(hours=6)
    delta = starts_at_utc - now_utc
    if not (-tolerance <= delta <= horizon):
        return

    user_ids = active_user_ids(sb)
    if not user_ids:
        return

    notification_orchestrator.notify_event_reminder(
        user_ids=user_ids,
        event_id=event.id,
        event_title=event.title,
        time_until=_format_time_description(delta),
        location=event.location or "TBD",
        delivery_mode="queued",
        background_tasks=background_tasks,
    )


def _student_id_for_user(sb, user_id: Optional[str]) -> Optional[str]:
    if not user_id:
        return None
    rows = (
        sb.table("students")
        .select("id")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    return rows[0].get("id") if rows else None


def _apply_attended(sb, rows: List[Dict[str, Any]], user_id: Optional[str]) -> None:
    """Set ``attended`` on event rows for the signed-in student, one query for the page."""
    student_id = _student_id_for_user(sb, user_id)
    attended_ids: set[str] = set()
    if student_id and rows:
        event_ids = [row["id"] for row in rows]
        attendance_rows = (
            sb.table("attendance")
            .select("event_id")
            .eq("student_id", student_id)
            .in_("event_id", event_ids)
            .is_("duplicate_of", None)
            .execute()
            .data
            or []
        )
        attended_ids = {row["event_id"] for row in attendance_rows if row.get("event_id")}
    for row in rows:
        row["attended"] = row["id"] in attended_ids


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").strip().lower()).strip("-")
    if not slug:
        raise HTTPException(status_code=400, detail="invalid_event_type_slug")
    return slug


def list_event_types(include_inactive: bool = False) -> EventTypeListResponse:
    sb = get_supabase_client()
    query = sb.table("event_types").select("id,slug,name,description,active,sort_order,created_at,updated_at")
    if not include_inactive:
        query = query.eq("active", True)
    rows = query.order("sort_order").order("name").execute().data or []
    return EventTypeListResponse(items=[EventType(**r) for r in rows])


def create_event_type(payload: EventTypeCreate) -> EventType:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="invalid_event_type_name")
    slug = _slugify(payload.slug or name)
    sb = get_supabase_client()
    existing = sb.table("event_types").select("id,slug,name").execute().data or []
    if any(
        str(r.get("slug") or "").lower() == slug or str(r.get("name") or "").strip().lower() == name.lower()
        for r in existing
    ):
        raise HTTPException(status_code=409, detail="event_type_exists")
    now_iso = clock.now().isoformat()
    row = {
        "slug": slug,
        "name": name,
        "description": payload.description.strip() if payload.description and payload.description.strip() else None,
        "active": True,
        "sort_order": int(payload.sort_order),
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    try:
        inserted = sb.table("event_types").insert(row).execute().data or []
    except APIError as exc:
        if getattr(exc, "code", None) == "23505":
            raise HTTPException(status_code=409, detail="event_type_exists") from exc
        raise
    created = inserted[0] if inserted else row
    return EventType(**created)


def update_event_type(type_id: str, payload: EventTypeUpdate) -> EventType:
    sb = get_supabase_client()
    found = sb.table("event_types").select("id,slug,name,description,active,sort_order,created_at,updated_at").eq("id", type_id).limit(1).execute().data or []
    if not found:
        raise HTTPException(status_code=404, detail="event_type_not_found")
    current = found[0]
    updates: Dict[str, Any] = {}
    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="invalid_event_type_name")
        existing = sb.table("event_types").select("id,name").execute().data or []
        if any(str(r.get("id")) != str(type_id) and str(r.get("name") or "").strip().lower() == name.lower() for r in existing):
            raise HTTPException(status_code=409, detail="event_type_exists")
        updates["name"] = name
    if payload.description is not None:
        updates["description"] = payload.description.strip() or None
    if payload.active is not None:
        updates["active"] = bool(payload.active)
    if payload.sort_order is not None:
        updates["sort_order"] = int(payload.sort_order)
    if not updates:
        return EventType(**current)
    updates["updated_at"] = clock.now().isoformat()
    try:
        updated_rows = sb.table("event_types").update(updates).eq("id", type_id).execute().data or []
    except APIError as exc:
        if getattr(exc, "code", None) == "23505":
            raise HTTPException(status_code=409, detail="event_type_exists") from exc
        raise
    updated = updated_rows[0] if updated_rows else {**current, **updates}
    return EventType(**updated)


def _validate_event_type_id(sb, event_type_id: Optional[str]) -> Optional[str]:
    if not event_type_id:
        return None
    rows = sb.table("event_types").select("id,name").eq("id", event_type_id).limit(1).execute().data or []
    if not rows:
        raise HTTPException(status_code=400, detail="invalid_event_type")
    return str(rows[0]["id"])


def _apply_event_types(sb, rows: List[Dict[str, Any]]) -> None:
    type_ids = list({str(r["event_type_id"]) for r in rows if r.get("event_type_id")})
    if not type_ids:
        return
    try:
        type_rows = sb.table("event_types").select("id,name").in_("id", type_ids).execute().data or []
        name_map = {str(t["id"]): t.get("name") for t in type_rows}
    except Exception:
        return
    for row in rows:
        tid = row.get("event_type_id")
        if tid:
            row["event_type_name"] = name_map.get(str(tid))


def _enrich_event_row(row: Dict[str, Any]) -> None:
    if row.get("image_path") and not row.get("image_url"):
        row["image_url"] = build_media_url(row.get("image_path"))
    if row.get("reminder_offsets_minutes") is None:
        row["reminder_offsets_minutes"] = list(DEFAULT_REMINDER_OFFSETS_MINUTES)


def list_upcoming_events(
    days: int = 30,
    limit: int = 50,
    cursor: Optional[str] = None,
    user_id: Optional[str] = None,
    event_type_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Compatibility route response for ``GET /events/upcoming``."""
    days = max(1, min(days, 90))
    response = list_events(
        when="upcoming",
        days=days,
        limit=limit,
        cursor=cursor,
        user_id=user_id,
        event_type_id=event_type_id,
    )
    record_event("events_upcoming_requests_total")
    record_event("events_upcoming_items_total", len(response.items))
    return {
        "items": [event.model_dump() for event in response.items],
        "next_cursor": response.next_cursor,
    }


def list_events(
    *,
    when: Literal["upcoming", "past"] = "upcoming",
    days: Optional[int] = None,
    limit: int = 50,
    cursor: Optional[str] = None,
    user_id: Optional[str] = None,
    event_type_id: Optional[str] = None,
) -> EventListResponse:
    """Upcoming (soonest first) or past (newest first) events, paged by ``timestamp|id`` cursor.

    An event in progress is still upcoming: that is when people look for it to check in.
    """
    limit = max(1, min(limit, 100))
    sb = get_supabase_client()
    now = clock.now()
    past = when == "past"
    query = sb.table("events").select("*")
    if event_type_id:
        query = query.eq("event_type_id", event_type_id)
    if past:
        query = query.lt("ends_at", now.isoformat())
    else:
        query = query.gte("ends_at", now.isoformat())
        if days is not None:
            upper = (now + timedelta(days=days)).isoformat()
            query = query.lt("starts_at", upper)

    if cursor:
        before, before_id = decode_timestamp_cursor(cursor)
        if before_id is None:
            query = (
                query.lt("starts_at", before)
                if past
                else query.gt("starts_at", before)
            )
        else:
            query = apply_cursor(
                query,
                "starts_at",
                "id",
                before,
                before_id,
                descending=past,
            )

    if past:
        query = query.order("starts_at", desc=True).order("id", desc=True)
    else:
        query = query.order("starts_at", desc=False).order("id", desc=False)
    rows = query.limit(limit + 1).execute().data or []
    items_rows = rows[:limit]
    next_cursor = None
    if len(rows) > limit and items_rows:
        last = items_rows[-1]
        next_cursor = encode_timestamp_cursor(last["starts_at"], last["id"])

    for row in items_rows:
        _enrich_event_row(row)
    _apply_event_types(sb, items_rows)
    _apply_attended(sb, items_rows, user_id)
    events = [Event(**row) for row in items_rows]
    return EventListResponse(items=events, next_cursor=next_cursor)


def list_event_attendees(event_id: str) -> EventAttendeesResponse:
    """Staff list of who checked in to an event, one counted row per student."""
    sb = get_supabase_client()
    event_rows = (
        sb.table("events")
        .select("id")
        .eq("id", event_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not event_rows:
        raise HTTPException(status_code=404, detail="event_not_found")

    rows = read_all(
        lambda: sb.table("attendance")
        .select("id,student_id,timestamp,method,duplicate_of")
        .eq("event_id", event_id)
        .is_("duplicate_of", None)
        .order("timestamp", desc=True)
    )
    student_ids = sorted({row["student_id"] for row in rows if row.get("student_id")})
    students: Dict[str, Dict[str, Any]] = {}
    if student_ids:
        student_rows = read_all_in(
            lambda: sb.table("students").select("id,first_name,last_name,batch_year,academic_year"), "id", student_ids
        )
        students = {student["id"]: student for student in student_rows}

    current_ec_year = ethiopian_year(clock.now().date())
    items = []
    for row in rows:
        student = students.get(row.get("student_id"), {})
        first = (student.get("first_name") or "").strip()
        last = (student.get("last_name") or "").strip()
        name = " ".join(part for part in (first, last) if part)
        items.append(
            EventAttendee(
                name=name,
                batch_year=student_batch_year(student, current_ec_year) if student else None,
                timestamp=row["timestamp"],
                method=row.get("method") or "manual",
            )
        )
    return EventAttendeesResponse(items=items)


def get_event(event_id: str, user_id: Optional[str] = None) -> Event:
    sb = get_supabase_client()
    # Use limit(1) instead of single(): single() raises PGRST116 on an unknown id
    # before we can return a 404.
    resp = (
        sb.table("events")
        .select("*")
        .eq("id", event_id)
        .limit(1)
        .execute()
    )
    rows = resp.data or []
    if not rows:
        raise HTTPException(status_code=404, detail="event_not_found")
    row = rows[0]
    _enrich_event_row(row)
    _apply_event_types(sb, [row])
    _apply_attended(sb, [row], user_id)
    return Event(**row)

def _serialize_dates(data: Dict[str, Any]) -> Dict[str, Any]:
    """Convert datetime objects to ISO strings (UTC) for persistence."""
    out = dict(data)
    for k in ("starts_at", "ends_at", "qr_opens_at", "qr_closes_at"):
        v = out.get(k)
        if isinstance(v, datetime):
            # Ensure naive UTC iso (DB column likely timestamptz; Supabase handles parsing)
            out[k] = v.isoformat()
    return out

def create_event(payload: EventCreate, *, background_tasks: Optional[BackgroundTasks] = None) -> Event:
    sb = get_supabase_client()
    if payload.event_type_id is not None:
        _validate_event_type_id(sb, payload.event_type_id)
    # EventCreate has already filled the QR window defaults and checked the times.
    insert_data = _serialize_dates(payload.model_dump())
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
    _apply_event_types(sb, [row])
    event = Event(**row)

    try:
        _queue_event_notifications(event, sb, background_tasks=background_tasks)
    except Exception as exc:
        logger.warning(
            "event_notification_failed",
            extra={"event_id": event.id, "error": str(exc)},
        )

    return event

def _merged_times(sb, event_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
    """The event's four times after the change, checked as a whole.

    Unchanged fields come from the stored event. A QR window still on its default
    (12 hours before the start, closing at the end) moves with the event; a window
    the admin chose stays and must still fit.
    """
    rows = sb.table("events").select("starts_at,ends_at,qr_opens_at,qr_closes_at").eq("id", event_id).limit(1).execute().data or []
    if not rows:
        raise HTTPException(status_code=404, detail="event_not_found")
    old_start, old_end, old_opens, old_closes = stored_event_times(rows[0])
    starts_at = changes.get("starts_at", old_start)
    ends_at = changes.get("ends_at", old_end)
    qr_opens_at = changes.get("qr_opens_at")
    if qr_opens_at is None:
        qr_opens_at = starts_at - QR_OPENS_BEFORE_START if old_opens == old_start - QR_OPENS_BEFORE_START else old_opens
    qr_closes_at = changes.get("qr_closes_at")
    if qr_closes_at is None:
        qr_closes_at = ends_at if old_closes == old_end else old_closes
    problem = event_times_error(starts_at, ends_at, qr_opens_at, qr_closes_at)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    return {"starts_at": starts_at, "ends_at": ends_at, "qr_opens_at": qr_opens_at, "qr_closes_at": qr_closes_at}


def update_event(event_id: str, payload: EventUpdate) -> Event:

    sb = get_supabase_client()
    update_data_raw = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not update_data_raw:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="no_fields_to_update")
    if "event_type_id" in update_data_raw and update_data_raw["event_type_id"]:
        _validate_event_type_id(sb, update_data_raw["event_type_id"])
    update_data_raw.update(_merged_times(sb, event_id, update_data_raw))
    update_data_raw["updated_at"] = clock.now().isoformat()
    update_data = _serialize_dates(update_data_raw)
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
    _apply_event_types(sb, [row])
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


def send_due_event_reminders() -> EventRemindersRunResponse:
    """Dispatch scheduled event reminders whose trigger time has passed (Q-d).

    Each (event_id, offset_minutes, scheduled_for) reminder fires at most once
    to active students (graduated, pending, rejected, and disabled excluded).
    """
    sb = get_supabase_client()
    now_utc = clock.now()
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    else:
        now_utc = now_utc.astimezone(timezone.utc)

    event_rows = read_all(
        lambda: sb.table("events")
        .select("id,title,starts_at,location,reminder_offsets_minutes")
        .gt("starts_at", now_utc.isoformat())
    )

    upcoming_events: List[Dict[str, Any]] = []
    for row in event_rows:
        starts_dt = _as_datetime(row.get("starts_at"))
        if starts_dt is None:
            continue
        starts_utc = starts_dt.replace(tzinfo=timezone.utc) if starts_dt.tzinfo is None else starts_dt.astimezone(timezone.utc)
        if starts_utc <= now_utc:
            continue
        offsets = row.get("reminder_offsets_minutes")
        if offsets is None:
            offsets = list(DEFAULT_REMINDER_OFFSETS_MINUTES)
        if not offsets:
            continue
        upcoming_events.append({**row, "_starts_utc": starts_utc, "_offsets": offsets})

    if not upcoming_events:
        return EventRemindersRunResponse(sent_count=0, items=[])

    event_ids = [str(ev["id"]) for ev in upcoming_events]
    existing_logs = read_all_in(
        lambda: sb.table("event_reminder_logs").select("id,event_id,offset_minutes,scheduled_for"),
        "event_id",
        event_ids,
    )
    sent_keys: set[tuple[str, int, str]] = set()
    for log in existing_logs:
        sched_dt = _as_datetime(log.get("scheduled_for"))
        if sched_dt is None:
            continue
        sched_utc = sched_dt.replace(tzinfo=timezone.utc) if sched_dt.tzinfo is None else sched_dt.astimezone(timezone.utc)
        sent_keys.add((str(log["event_id"]), int(log["offset_minutes"]), sched_utc.isoformat()))

    user_ids = active_user_ids(sb)

    dispatched: List[EventReminderDispatchedItem] = []
    for ev in upcoming_events:
        event_id = str(ev["id"])
        title = str(ev.get("title") or "")
        location = ev.get("location") or "TBD"
        starts_utc: datetime = ev["_starts_utc"]
        for offset in ev["_offsets"]:
            offset_int = int(offset)
            scheduled_for = starts_utc - timedelta(minutes=offset_int)
            if scheduled_for > now_utc:
                continue
            key = (event_id, offset_int, scheduled_for.isoformat())
            if key in sent_keys:
                continue

            # Log first: the unique key lets only one of two overlapping runs send it.
            try:
                [log] = sb.table("event_reminder_logs").insert(
                    {
                        "event_id": event_id,
                        "offset_minutes": offset_int,
                        "scheduled_for": scheduled_for.isoformat(),
                        "recipient_count": len(user_ids),
                        "sent_at": now_utc.isoformat(),
                    }
                ).execute().data
            except APIError as exc:
                if getattr(exc, "code", None) == "23505":
                    continue
                raise
            if user_ids:
                try:
                    notification_orchestrator.notify_event_reminder(
                        user_ids=user_ids,
                        event_id=event_id,
                        event_title=title,
                        time_until=_format_time_until(starts_utc - now_utc),
                        location=location,
                        delivery_mode="queued",
                    )
                except Exception:
                    sb.table("event_reminder_logs").delete().eq("id", log["id"]).execute()  # try again next run
                    raise
            sent_keys.add(key)
            record_event("event_scheduled_reminder_sent")
            dispatched.append(
                EventReminderDispatchedItem(
                    event_id=event_id,
                    event_title=title,
                    offset_minutes=offset_int,
                    scheduled_for=scheduled_for,
                    recipient_count=len(user_ids),
                )
            )

    return EventRemindersRunResponse(sent_count=len(dispatched), items=dispatched)
