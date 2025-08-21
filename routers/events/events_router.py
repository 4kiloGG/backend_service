from fastapi import APIRouter, Query
from typing import Optional, Dict, Any
from services.events import list_upcoming_events

router = APIRouter(prefix="/events", tags=["Events"])

@router.get("/upcoming")
def upcoming_route(days: int = Query(30, ge=1, le=90), limit: int = Query(50, ge=1, le=100), cursor: Optional[str] = Query(None)) -> Dict[str, Any]:
    return list_upcoming_events(days=days, limit=limit, cursor=cursor)
