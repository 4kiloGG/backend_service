from typing import Dict, Optional, Literal
from pydantic import BaseModel, Field, field_validator


# Allowed reaction types (expandable later if needed)
ReactionType = Literal['like', 'love', 'haha', 'wow', 'sad', 'angry', 'clap', 'pray', 'thanks', 'thumbs_down']
ALLOWED_REACTIONS = {'like', 'love', 'haha', 'wow', 'sad', 'angry', 'clap', 'pray', 'thanks', 'thumbs_down'}

# Allowed target types for reactions
TargetType = Literal['blog_post', 'forum_post', 'forum_comment', 'recording_comment']
ALLOWED_TARGET_TYPES = {'blog_post', 'forum_post', 'forum_comment', 'recording_comment'}


class ReactionRequest(BaseModel):
    reaction: ReactionType = Field(description="Reaction type, e.g., 'like'")

    @field_validator('reaction')
    @classmethod
    def _validate_reaction(cls, v: str):  # type: ignore[override]
        if v not in ALLOWED_REACTIONS:
            raise ValueError('invalid_reaction')
        return v


class ReactionSummaryResponse(BaseModel):
    counts: Dict[str, int] = Field(default_factory=dict)
    my_reaction: Optional[str] = None
