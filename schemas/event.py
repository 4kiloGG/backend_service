from pydantic import BaseModel, field_validator, Field
from typing import Optional
from datetime import datetime

class Event(BaseModel):
    id: str
    title: str
    description: Optional[str]
    starts_at: datetime
    ends_at: Optional[datetime]
    location: Optional[str]
    image_path: Optional[str] = None
    image_alt: Optional[str] = None
    image_url: Optional[str] = Field(default=None, description="Publicly accessible URL for the image (server-computed)")
    created_at: datetime

class EventCreate(BaseModel):
    title: str
    description: Optional[str] = None
    starts_at: datetime
    ends_at: Optional[datetime] = None
    location: Optional[str] = None
    image_path: Optional[str] = None
    image_alt: Optional[str] = None

    @field_validator("ends_at")
    @classmethod
    def validate_ends(cls, v, info):  # type: ignore[override]
        # could compare with starts_at if available in values
        return v

class EventUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    location: Optional[str] = None
    image_path: Optional[str] = None
    image_alt: Optional[str] = None
