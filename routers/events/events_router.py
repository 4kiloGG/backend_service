from fastapi import APIRouter, Query, Depends, BackgroundTasks
from typing import Optional, Dict, Any
from services.events import list_upcoming_events, create_event, update_event, delete_event, get_event
from schemas.event import Event, EventCreate, EventUpdate
from security.authz import require_role

router = APIRouter(prefix="/events", tags=["Events"])

@router.get("/upcoming")
def upcoming_route(days: int = Query(30, ge=1, le=90), limit: int = Query(50, ge=1, le=100), cursor: Optional[str] = Query(None)) -> Dict[str, Any]:
    return list_upcoming_events(days=days, limit=limit, cursor=cursor)


@router.get("/{event_id}", response_model=Event)
def get_event_route(event_id: str):
    return get_event(event_id)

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
