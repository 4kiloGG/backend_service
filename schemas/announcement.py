# Pydantic models for announcements
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List
from datetime import datetime
import uuid

MAX_TAGS = 6
MAX_TAG_LENGTH = 24
MIN_TAG_LENGTH = 2

def _normalize_tag(t: str) -> str:
	return t.strip().lower()

class Announcement(BaseModel):
	id: uuid.UUID
	title: str
	body: str
	tags: List[str] = []
	created_by: Optional[str] = None
	image_path: Optional[str] = None
	image_alt: Optional[str] = None
	image_url: Optional[str] = Field(default=None, description="Publicly accessible URL for the image (server-computed)")
	created_at: datetime
	updated_at: datetime

class AnnouncementSummary(BaseModel):
	id: uuid.UUID
	title: str
	tags: List[str] = []
	image_path: Optional[str] = None
	image_alt: Optional[str] = None
	image_url: Optional[str] = Field(default=None, description="Publicly accessible URL for the image (server-computed)")
	created_at: datetime

class AnnouncementCreate(BaseModel):
	title: str = Field(min_length=1, max_length=120)
	body: str = Field(min_length=1, max_length=2000)
	tags: Optional[List[str]] = Field(default=None, description="Optional list of lowercase tags")
	image_path: Optional[str] = Field(default=None, description="Relative storage path of image")
	image_alt: Optional[str] = Field(default=None, max_length=140)

	@field_validator("tags")
	@classmethod
	def validate_tags(cls, v: Optional[List[str]]):
		if v is None:
			return v
		if len(v) > MAX_TAGS:
			raise ValueError(f"too many tags (max {MAX_TAGS})")
		normalized = []
		seen = set()
		for raw in v:
			if not isinstance(raw, str):
				raise ValueError("tag must be string")
			_tag = _normalize_tag(raw)
			if len(_tag) < MIN_TAG_LENGTH or len(_tag) > MAX_TAG_LENGTH:
				raise ValueError(f"tag length must be {MIN_TAG_LENGTH}-{MAX_TAG_LENGTH}")
			# allowed pattern: a-z0-9- only
			for ch in _tag:
				if not (ch.isdigit() or ("a" <= ch <= "z") or ch == "-"):
					raise ValueError("invalid tag character")
			if _tag not in seen:
				seen.add(_tag)
				normalized.append(_tag)
		return normalized

class AnnouncementListResponse(BaseModel):
	items: List[AnnouncementSummary]
	next_cursor: Optional[str] = None

class AnnouncementUpdate(BaseModel):
	title: Optional[str] = Field(default=None, min_length=1, max_length=120)
	body: Optional[str] = Field(default=None, min_length=1, max_length=2000)
	tags: Optional[List[str]] = None
	image_path: Optional[str] = None
	image_alt: Optional[str] = Field(default=None, max_length=140)

	@field_validator("tags")
	@classmethod
	def validate_tags(cls, v: Optional[List[str]]):  # reuse logic
		if v is None:
			return v
		return AnnouncementCreate.validate_tags(v)  # type: ignore
