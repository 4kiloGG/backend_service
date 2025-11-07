from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, ConfigDict


SessionBlockType = Literal[
    "summary",
    "notes",
    "discussion",
    "assignment",
    "resource_group",
    "announcement",
    "other",
]

SessionResourceType = Literal[
    "pdf",
    "audio",
    "video",
    "image",
    "link",
    "document",
    "other",
]


class SessionResource(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    id: str
    block_id: str
    resource_type: SessionResourceType
    title: str
    description: str | None = None
    url: str | None = None
    storage_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SessionBlock(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    id: str
    session_id: str
    block_type: SessionBlockType
    heading: str | None = None
    content: dict[str, Any] = Field(default_factory=dict)
    sequence: int = Field(default=1, ge=1)
    resources: list[SessionResource] = Field(default_factory=list)


class SessionContentBundle(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    session_id: str
    blocks: list[SessionBlock] = Field(default_factory=list)
