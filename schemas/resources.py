from __future__ import annotations

import re

from pydantic import BaseModel, Field, HttpUrl, model_validator
from typing import Literal, Optional, List
from datetime import datetime

ResourceType = Literal["academic", "spiritual_book", "song"]


class ResourceBase(BaseModel):
    type: ResourceType
    title: str = Field(min_length=1, max_length=240)
    description: Optional[str] = Field(default=None, description="Optional description or summary")
    author: Optional[str] = Field(default=None, max_length=160)
    year: Optional[int] = Field(default=None, ge=0, le=9999)

    # Songs-only (kept nullable for non-song rows)
    media_url: Optional[str] = Field(default=None, description="External media URL for songs (e.g., YouTube)")
    lyrics_text: Optional[str] = Field(default=None, description="Plain lyrics text for songs")


_SONG_URL = re.compile(r"^(https?|rtsp)://", re.IGNORECASE)


def song_field_error(type_: str, media_url: Optional[str], lyrics_text: Optional[str]) -> Optional[str]:
    """The database rule for song fields, as a message naming the field (None when it holds).

    A song needs an http(s) or rtsp ``media_url`` and non-empty ``lyrics_text``;
    other types carry neither.
    """
    if type_ == "song":
        if not media_url:
            return "media_url is required for a song"
        if not _SONG_URL.match(media_url):
            return "media_url must start with http://, https:// or rtsp://"
        if not (lyrics_text or "").strip():
            return "lyrics_text is required for a song"
        return None
    if media_url is not None:
        return "media_url is only for songs"
    if lyrics_text is not None:
        return "lyrics_text is only for songs"
    return None


class Resource(ResourceBase):
    id: str
    created_at: datetime
    updated_at: Optional[datetime] = None


class ResourceAsset(BaseModel):
    id: str
    resource_id: str
    kind: Literal["pdf", "doc", "image"]
    storage_path: str
    mime: Optional[str] = None
    bytes: Optional[int] = None
    checksum: Optional[str] = None
    created_at: datetime


class AcademicMeta(BaseModel):
    resource_id: str
    academic_type: Literal["book", "exam_paper", "other"]
    course_code: Optional[str] = None
    department: Optional[str] = None
    semester: Optional[str] = None
    academic_year: Optional[str] = None
    exam_type: Optional[str] = None


class ResourceDetail(Resource):
    assets: List[ResourceAsset] = Field(default_factory=list)
    academic_meta: Optional[AcademicMeta] = None


class ResourceListResponse(BaseModel):
    items: List[Resource]
    next_cursor: Optional[str] = None


class ResourceCreate(ResourceBase):
    # For create we allow providing academic_meta only when type=academic
    academic_meta: Optional[AcademicMeta] = None

    @model_validator(mode="after")
    def _song_fields_fit_the_type(self):
        error = song_field_error(self.type, self.media_url, self.lyrics_text)
        if error:
            raise ValueError(error)
        return self


class ResourceUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    author: Optional[str] = None
    year: Optional[int] = None
    media_url: Optional[str] = None
    lyrics_text: Optional[str] = None
    # academic_meta can be updated via separate endpoint later if needed


class AssetUploadResult(BaseModel):
    id: str
    resource_id: str
    kind: Literal["pdf", "doc", "image"]
    storage_path: str
    mime: Optional[str] = None
    bytes: Optional[int] = None
    url: Optional[str] = Field(default=None, description="Public URL if bucket is public; otherwise use signed URL endpoint")
