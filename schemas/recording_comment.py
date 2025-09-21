from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import uuid

class RecordingComment(BaseModel):
    id: uuid.UUID
    recording_id: uuid.UUID
    student_id: uuid.UUID
    parent_comment_id: Optional[str] = None
    body: str
    sentiment: str = "neutral"
    created_at: datetime
    replies: Optional[List['RecordingComment']] = None

class RecordingCommentCreate(BaseModel):
    recording_id: uuid.UUID
    body: str
    parent_comment_id: Optional[str] = None

class RecordingCommentListResponse(BaseModel):
    items: List[RecordingComment]

RecordingComment.model_rebuild()
