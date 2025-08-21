# Pydantic models for announcements
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime

class Announcement(BaseModel):
	id: str
	title: str
	body: str
	created_by: Optional[str] = None
	created_at: datetime
	updated_at: datetime

class AnnouncementSummary(BaseModel):
	id: str
	title: str
	created_at: datetime

class AnnouncementCreate(BaseModel):
	title: str = Field(min_length=1, max_length=120)
	body: str = Field(min_length=1, max_length=2000)

class AnnouncementListResponse(BaseModel):
	items: List[AnnouncementSummary]
	next_cursor: Optional[str] = None
