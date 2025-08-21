from fastapi import APIRouter, Query
from typing import Optional
from schemas.announcement import (
	Announcement,
	AnnouncementListResponse,
	AnnouncementCreate,
)
from services.announcements import (
	list_announcements,
	get_announcement,
	create_announcement,
)

router = APIRouter(prefix="/announcements", tags=["Announcements"])

@router.get("/", response_model=AnnouncementListResponse)
def list_route(limit: int = Query(20, ge=1, le=100), cursor: Optional[str] = None, tag: Optional[str] = Query(None, description="Filter by single tag")):
	return list_announcements(limit=limit, cursor=cursor, tag=tag)

@router.get("/{announcement_id}", response_model=Announcement)
def get_route(announcement_id: str):
	return get_announcement(announcement_id)

@router.post("/", response_model=Announcement)
def create_route(payload: AnnouncementCreate):
	# TODO(role): restrict to admin/moderator roles in future phase
	return create_announcement(payload)
