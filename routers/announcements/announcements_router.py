from fastapi import APIRouter, Query, Depends, BackgroundTasks
from typing import Optional
from schemas.announcement import (
	Announcement,
	AnnouncementListResponse,
	AnnouncementCreate,
	AnnouncementUpdate,
)
from services.announcements import (
	list_announcements,
	get_announcement,
	create_announcement,
	update_announcement,
	delete_announcement,
)
from security.authz import require_role

router = APIRouter(prefix="/announcements", tags=["Announcements"])

@router.get("", response_model=AnnouncementListResponse)
def list_route(limit: int = Query(20, ge=1, le=100), cursor: Optional[str] = None, tag: Optional[str] = Query(None, description="Filter by single tag")):
	return list_announcements(limit=limit, cursor=cursor, tag=tag)

@router.get("/{announcement_id}", response_model=Announcement)
def get_route(announcement_id: str):
	return get_announcement(announcement_id)

@router.post("/", response_model=Announcement, dependencies=[Depends(require_role("admin"))])
def create_route(payload: AnnouncementCreate, background_tasks: BackgroundTasks):
	return create_announcement(payload, background_tasks=background_tasks)

@router.put("/{announcement_id}", response_model=Announcement, dependencies=[Depends(require_role("admin"))])
def update_route(announcement_id: str, payload: AnnouncementUpdate):
	return update_announcement(announcement_id, payload)

@router.patch("/{announcement_id}", response_model=Announcement, dependencies=[Depends(require_role("admin"))])
def patch_route(announcement_id: str, payload: AnnouncementUpdate):
	"""Alias for partial update (same semantics as PUT)."""
	return update_announcement(announcement_id, payload)

@router.delete("/{announcement_id}", status_code=204, dependencies=[Depends(require_role("admin"))])
def delete_route(announcement_id: str):
	delete_announcement(announcement_id)
	return None
