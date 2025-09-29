from __future__ import annotations

from pydantic import BaseModel, Field, HttpUrl
from typing import Literal, Optional, List
from datetime import datetime

ResourceType = Literal["academic", "spiritual_book", "song"]


class ResourceBase(BaseModel):
    type: ResourceType
    title: str = Field(min_length=1, max_length=240)
    description: Optional[str] = Field(default=None, description="Optional description or summary")
    language: Optional[str] = Field(default=None, max_length=40)
    author: Optional[str] = Field(default=None, max_length=160)
    year: Optional[int] = Field(default=None, ge=0, le=9999)

    # Songs-only (kept nullable for non-song rows)
    media_url: Optional[str] = Field(default=None, description="External media URL for songs (e.g., YouTube)")
    lyrics_text: Optional[str] = Field(default=None, description="Plain lyrics text for songs")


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


class ResourceUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    language: Optional[str] = None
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
