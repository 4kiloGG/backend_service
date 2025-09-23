from pydantic import BaseModel, field_validator, Field
from typing import Optional
from datetime import datetime
import uuid

class Event(BaseModel):
    id: uuid.UUID
    title: str
    description: Optional[str]
    starts_at: datetime
    ends_at: Optional[datetime]
    location: Optional[str]
    image_path: Optional[str] = None
    image_alt: Optional[str] = None
    image_url: Optional[str] = Field(default=None, description="Publicly accessible URL for the image (server-computed)")
    created_at: datetime
    updated_at: Optional[datetime] = None

class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, description="Optional markdown description")
    starts_at: datetime
    ends_at: Optional[datetime] = None
    location: Optional[str] = Field(default=None, max_length=160)
    image_path: Optional[str] = None
    image_alt: Optional[str] = Field(default=None, max_length=140)

    @field_validator("description")
    @classmethod
    def validate_description(cls, v):  # type: ignore[override]
        if v is None:
            return v
        if not v.strip():
            # Normalize empty/whitespace-only to None to satisfy DB check constraints
            return None
        return v

    @field_validator("ends_at")
    @classmethod
    def validate_ends(cls, v, info):  # type: ignore[override]
        if v is None:
            return v
        starts_at = info.data.get("starts_at") if hasattr(info, 'data') else None  # pydantic v2 safe access
        if starts_at and v < starts_at:
            raise ValueError("ends_at_before_starts_at")
        return v

class EventUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    location: Optional[str] = None
    image_path: Optional[str] = None
    image_alt: Optional[str] = None

    @field_validator("description")
    @classmethod
    def validate_update_description(cls, v):  # type: ignore[override]
        if v is None:
            return v
        if not v.strip():
            # Treat empty string as request to clear description
            return None
        return v

    @field_validator("ends_at")
    @classmethod
    def validate_update_ends(cls, v, info):  # type: ignore[override]
        if v is None:
            return v
        starts_at = info.data.get("starts_at") if hasattr(info, 'data') else None
        # If starts_at not in payload we can't fully validate ordering here; service can enforce later if needed
        if starts_at and v < starts_at:
            raise ValueError("ends_at_before_starts_at")
        return v
