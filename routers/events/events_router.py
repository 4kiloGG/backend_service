from fastapi import APIRouter, Query, Depends, BackgroundTasks
from typing import Optional, Dict, Any, Literal
from services.events import (
    list_events,
    list_event_attendees,
    list_upcoming_events,
    create_event,
    update_event,
    delete_event,
    get_event,
)
from schemas.event import Event, EventAttendeesResponse, EventCreate, EventListResponse, EventUpdate
from security.authz import get_optional_user, require_role, UserContext

router = APIRouter(prefix="/events", tags=["Events"])

@router.get("", response_model=EventListResponse, summary="List upcoming or past events")
def list_events_route(
    when: Literal["past", "upcoming"] = Query("upcoming"),
    days: Optional[int] = Query(None, ge=1, le=90),
    limit: int = Query(50, ge=1, le=100),
    cursor: Optional[str] = Query(None),
    user: Optional[UserContext] = Depends(get_optional_user),
):
    """Upcoming events are soonest first; past events are newest first."""
    return list_events(
        when=when,
        days=days,
        limit=limit,
        cursor=cursor,
        user_id=user.user_id if user else None,
    )


@router.get("/upcoming")
def upcoming_route(
    days: int = Query(30, ge=1, le=90),
    limit: int = Query(50, ge=1, le=100),
    cursor: Optional[str] = Query(None),
    user: Optional[UserContext] = Depends(get_optional_user),
) -> Dict[str, Any]:
    return list_upcoming_events(
        days=days, limit=limit, cursor=cursor, user_id=user.user_id if user else None
    )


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
