from pydantic import BaseModel, Field, field_validator
from typing import Optional, List
from datetime import datetime
import re
import uuid

SLUG_RE = re.compile(r"^[a-z0-9]+(?:[-][a-z0-9]+)*$")

class ImageItem(BaseModel):
    path: str
    alt: Optional[str] = Field(default=None, max_length=140)
    order: int = 0

class BlogPost(BaseModel):
    id: str
    slug: str
    title: str
    summary: Optional[str] = None
    body_markdown: str
    hero_image_path: Optional[str] = None
    hero_image_url: Optional[str] = None
    images: List[ImageItem] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    author_user_id: str
    status: str
    published_at: Optional[datetime] = None
    comment_count: int = Field(0, description="Visible comments on the post, kept by the database")
    created_at: datetime
    updated_at: datetime

class BlogPostCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    summary: Optional[str] = Field(default=None, max_length=300)
    body_markdown: str = Field(min_length=1, max_length=20000)
    hero_image_path: Optional[str] = None
    images: Optional[List[ImageItem]] = None
    tags: Optional[List[str]] = None
    status: Optional[str] = Field(default="draft")  # draft or published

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

    @field_validator("status")
    @classmethod
    def validate_status(cls, v):  # type: ignore[override]
        if v not in ("draft", "published"):
            raise ValueError("invalid_status")
        return v

class BlogPostUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    summary: Optional[str] = Field(default=None, max_length=300)
    body_markdown: Optional[str] = Field(default=None, min_length=1, max_length=20000)
    hero_image_path: Optional[str] = None
    images: Optional[List[ImageItem]] = None
    tags: Optional[List[str]] = None
    status: Optional[str] = None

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

    @field_validator("status")
    @classmethod
    def validate_status(cls, v):  # type: ignore[override]
        if v is None:
            return v
        if v not in ("draft", "published"):
            raise ValueError("invalid_status")
        return v

class BlogListResponse(BaseModel):
    items: list[BlogPost]
    next_cursor: Optional[str] = None


# -------------------- Comments --------------------
class BlogComment(BaseModel):
    id: str
    post_id: str
    author_user_id: str
    author_name: Optional[str] = None
    body_markdown: str
    created_at: datetime
    updated_at: datetime
    parent_id: Optional[str] = None
    reply_count: int = 0


class BlogCommentsListResponse(BaseModel):
    comments: list[BlogComment]
    next_cursor: Optional[str] = None
    has_more: bool = False


class CreateBlogCommentRequest(BaseModel):
    body_markdown: str = Field(min_length=1, max_length=5000)
    parent_id: Optional[str] = None

    @field_validator("parent_id")
    @classmethod
    def validate_uuid(cls, v):  # type: ignore[override]
        if v is None:
            return v
        try:
            uuid.UUID(str(v))
        except Exception:
            raise ValueError("invalid_parent_id")
        return v


class UpdateBlogCommentRequest(BaseModel):
    body_markdown: Optional[str] = Field(default=None, min_length=1, max_length=5000)
