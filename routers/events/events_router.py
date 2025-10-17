from datetime import datetime, timedelta, timezone
import logging
from fastapi import APIRouter, Query, Depends
from typing import Optional, Dict, Any
from services.events import list_upcoming_events, create_event, update_event, delete_event, get_event
from schemas.event import Event, EventCreate, EventUpdate
from security.authz import require_role
from core.supabase.client import get_supabase_client
from services.notifications.integrator import notification_integrator

logger = logging.getLogger("events_router")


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

router = APIRouter(prefix="/events", tags=["Events"])

@router.get("/upcoming")
def upcoming_route(days: int = Query(30, ge=1, le=90), limit: int = Query(50, ge=1, le=100), cursor: Optional[str] = Query(None)) -> Dict[str, Any]:
    return list_upcoming_events(days=days, limit=limit, cursor=cursor)


@router.get("/{event_id}", response_model=Event)
def get_event_route(event_id: str):
    return get_event(event_id)

@router.post("/", response_model=Event, dependencies=[Depends(require_role("admin"))])
def create_event_route(payload: EventCreate):
    event = create_event(payload)

    try:
        starts_at = event.starts_at
        if starts_at.tzinfo is not None:
            starts_at_utc = starts_at.astimezone(timezone.utc)
        else:
            starts_at_utc = starts_at.replace(tzinfo=timezone.utc)

        now_utc = datetime.now(timezone.utc)
        horizon = timedelta(days=7)
        tolerance = timedelta(hours=6)
        delta = starts_at_utc - now_utc
        if -tolerance <= delta <= horizon:
                supabase = get_supabase_client()
                response = (
                    supabase.table("students")
                    .select("user_id")
                    .eq("account_verified", "active")
                )
                result = response.execute()
                rows = result.data or []
                user_ids = [row.get("user_id") for row in rows if row.get("user_id")]
                if user_ids:
                    notification_integrator.notify_event_reminder(
                        user_ids=user_ids,
                        event_id=event.id,
                        event_title=event.title,
                         time_until=_format_time_description(delta),
                        location=event.location or "TBD",
                    )
    except Exception as exc:
        logger.warning("event_notification_failed", extra={"event_id": event.id, "error": str(exc)})

    return event

@router.put("/{event_id}", response_model=Event, dependencies=[Depends(require_role("admin"))])
def update_event_route(event_id: str, payload: EventUpdate):
    return update_event(event_id, payload)

@router.delete("/{event_id}", status_code=204, dependencies=[Depends(require_role("admin"))])
def delete_event_route(event_id: str):
    delete_event(event_id)
    return None
