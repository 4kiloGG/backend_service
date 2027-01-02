from pydantic import BaseModel, Field, field_validator
from typing import Optional, List
from datetime import datetime
import uuid

FORUM_CATEGORIES = {"general", "spiritual", "academic", "help", "course", "recording"}

class ImageItem(BaseModel):
    path: str
    alt: Optional[str] = Field(default=None, max_length=140)
    order: int = 0

class ForumPost(BaseModel):
    id: str
    title: str
    body_markdown: str
    category: str
    images: List[ImageItem] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    author_user_id: str
    author_name: Optional[str] = None
    locked: bool = False
    comment_count: int = Field(0, description="Visible comments on the post, kept by the database")
    created_at: datetime
    updated_at: datetime

class ForumPostCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body_markdown: str = Field(min_length=1, max_length=20000)
    category: str = Field(default="general")
    images: Optional[List[ImageItem]] = None
    tags: Optional[List[str]] = None

    @field_validator("category")
    @classmethod
    def validate_category(cls, v):  # type: ignore[override]
        if v not in FORUM_CATEGORIES:
            raise ValueError("invalid_category")
        return v

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, v):  # type: ignore[override]
        if v is None:
            return []
        uniq = []
        for t in v:
            t2 = t.strip().lower()
            if t2 and t2 not in uniq:
                uniq.append(t2)
        return uniq

class ForumPostUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    body_markdown: Optional[str] = Field(default=None, min_length=1, max_length=20000)
    category: Optional[str] = None
    images: Optional[List[ImageItem]] = None
    tags: Optional[List[str]] = None
    locked: Optional[bool] = None

    @field_validator("category")
    @classmethod
    def validate_category(cls, v):  # type: ignore[override]
        if v is None:
            return v
        if v not in FORUM_CATEGORIES:
            raise ValueError("invalid_category")
        return v

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, v):  # type: ignore[override]
        if v is None:
            return v
        uniq = []
        for t in v:
            t2 = t.strip().lower()
            if t2 and t2 not in uniq:
                uniq.append(t2)
        return uniq

class ForumComment(BaseModel):
    id: str
    post_id: str
    parent_id: Optional[str] = None
    depth: int
    body_markdown: str
    author_user_id: str
    author_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    reply_count: int = 0

class ForumCommentCreate(BaseModel):
    post_id: str
    parent_id: Optional[str] = None
    body_markdown: str = Field(min_length=1, max_length=5000)

class ForumCommentUpdate(BaseModel):
    body_markdown: Optional[str] = Field(default=None, min_length=1, max_length=5000)

class ForumPostListResponse(BaseModel):
    items: list[ForumPost]
    next_cursor: Optional[str] = None

class ForumCommentListResponse(BaseModel):
    comments: list[ForumComment]
    next_cursor: Optional[str] = None
    has_more: bool = False
