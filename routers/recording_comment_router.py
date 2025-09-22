from fastapi import APIRouter, Depends
from typing import Optional
from schemas.recording_comment import RecordingComment, RecordingCommentCreate, RecordingCommentListResponse
from services.recording_comment import list_recording_comments, create_recording_comment
from security.authz import get_current_user, UserContext, require_min_role

router = APIRouter(prefix="/recording-comments", tags=["RecordingComments"])

@router.get("/", response_model=RecordingCommentListResponse)
def get_comments(recording_id: str):
    return list_recording_comments(recording_id)

@router.post("/", response_model=RecordingComment, dependencies=[Depends(require_min_role("student"))])
def post_comment(payload: RecordingCommentCreate, user: UserContext = Depends(get_current_user)):
    # Pass auth user id; service resolves or errors if student profile missing
    return create_recording_comment(payload, user.user_id)
