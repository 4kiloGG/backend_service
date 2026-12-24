from fastapi import APIRouter, Query, Depends, BackgroundTasks
from typing import Optional, Dict, Any, Literal
from services.events import (
    create_event,
    create_event_type,
    delete_event,
    get_event,
    list_event_attendees,
    list_event_types,
    list_events,
    list_upcoming_events,
    send_due_event_reminders,
    update_event,
    update_event_type,
)
from schemas.event import (
    Event,
    EventAttendeesResponse,
    EventCreate,
    EventListResponse,
    EventRemindersRunResponse,
    EventType,
    EventTypeCreate,
    EventTypeListResponse,
    EventTypeUpdate,
    EventUpdate,
)
from security.authz import get_optional_user, require_role, UserContext

router = APIRouter(prefix="/events", tags=["Events"])


@router.get("/types", response_model=EventTypeListResponse, summary="List event types")
def list_event_types_route(
    include_inactive: bool = Query(False),
    user: Optional[UserContext] = Depends(get_optional_user),
):
    allow_inactive = bool(include_inactive and user and user.role == "admin")
    return list_event_types(include_inactive=allow_inactive)


@router.post(
    "/types",
    response_model=EventType,
    status_code=201,
    dependencies=[Depends(require_role("admin"))],
    summary="Create an event type",
)
def create_event_type_route(payload: EventTypeCreate):
    return create_event_type(payload)


@router.patch(
    "/types/{type_id}",
    response_model=EventType,
    dependencies=[Depends(require_role("admin"))],
    summary="Update or deactivate an event type",
)
def update_event_type_route(type_id: str, payload: EventTypeUpdate):
    return update_event_type(type_id, payload)


@router.get("", response_model=EventListResponse, summary="List upcoming or past events")
def list_events_route(
    when: Literal["past", "upcoming"] = Query("upcoming"),
    days: Optional[int] = Query(None, ge=1, le=90),
    event_type_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    cursor: Optional[str] = Query(None),
    user: Optional[UserContext] = Depends(get_optional_user),
):
    """Upcoming events are soonest first; past events are newest first."""
    return list_events(
        when=when,
        days=days,
        event_type_id=event_type_id,
        limit=limit,
        cursor=cursor,
        user_id=user.user_id if user else None,
    )


@router.get("/upcoming")
def upcoming_route(
    days: int = Query(30, ge=1, le=90),
    event_type_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    cursor: Optional[str] = Query(None),
    user: Optional[UserContext] = Depends(get_optional_user),
) -> Dict[str, Any]:
    return list_upcoming_events(
        days=days,
        event_type_id=event_type_id,
        limit=limit,
        cursor=cursor,
        user_id=user.user_id if user else None,
    )


@router.post(
    "/reminders/run",
    response_model=EventRemindersRunResponse,
    dependencies=[Depends(require_role("admin"))],
    summary="Dispatch due scheduled event reminders",
)
def run_event_reminders_route():
    return send_due_event_reminders()


@router.get(
    "/{event_id}/attendees",
    response_model=EventAttendeesResponse,
    dependencies=[Depends(require_role("admin", "qr-moderator"))],
    summary="List event attendees",
)
def list_event_attendees_route(event_id: str):
    """Counted check-ins for an event, newest first, with repeat check-ins skipped."""
    return list_event_attendees(event_id)


@router.get("/{event_id}", response_model=Event)
def get_event_route(event_id: str, user: Optional[UserContext] = Depends(get_optional_user)):
    return get_event(event_id, user_id=user.user_id if user else None)

@router.post("/", response_model=Event, dependencies=[Depends(require_role("admin"))])
def create_event_route(payload: EventCreate, background_tasks: BackgroundTasks):
    return create_event(payload, background_tasks=background_tasks)

@router.put("/{event_id}", response_model=Event, dependencies=[Depends(require_role("admin"))])
def update_event_route(event_id: str, payload: EventUpdate):
    return update_event(event_id, payload)

@router.delete("/{event_id}", status_code=204, dependencies=[Depends(require_role("admin"))])
def delete_event_route(event_id: str):
    delete_event(event_id)
    return None
