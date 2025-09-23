import uuid
from typing import Optional, List
from fastapi import HTTPException
from datetime import datetime
from core.supabase.client import get_supabase_client
from schemas.recording_comment import RecordingComment, RecordingCommentCreate, RecordingCommentListResponse
from utils.uuid_utils import ensure_uuid

def list_recording_comments(recording_id: str) -> RecordingCommentListResponse:
    recording_id = ensure_uuid(recording_id, "recording_id")
    sb = get_supabase_client()
    resp = sb.table("recording_comments").select("*").eq("recording_id", recording_id).order("created_at", desc=False).execute()
    rows = resp.data or []
    # Build parent/child tree
    comments = {}
    root_comments = []
    for row in rows:
        comment = RecordingComment(**row, replies=[])
        comments[comment.id] = comment
    for comment in comments.values():
        if comment.parent_comment_id and comment.parent_comment_id in comments:
            comments[comment.parent_comment_id].replies.append(comment)
        else:
            root_comments.append(comment)
    return RecordingCommentListResponse(items=root_comments)

def create_recording_comment(payload: RecordingCommentCreate, student_id: str) -> RecordingComment:
    student_id = ensure_uuid(student_id, "student_id")
    if payload.recording_id:
        payload.recording_id = ensure_uuid(payload.recording_id, "recording_id")
    if payload.parent_comment_id:
        payload.parent_comment_id = ensure_uuid(payload.parent_comment_id, "parent_comment_id")
    sb = get_supabase_client()
    data = {
        "recording_id": payload.recording_id,
        "student_id": student_id,
        "body": payload.body,
        "parent_comment_id": payload.parent_comment_id,
        "sentiment": "neutral",
        "created_at": datetime.utcnow().isoformat()
    }
    resp = sb.table("recording_comments").insert(data).execute()
    rows = resp.data or []
    if not rows:
        raise HTTPException(status_code=500, detail="comment_create_failed")
    return RecordingComment(**rows[0], replies=[])
