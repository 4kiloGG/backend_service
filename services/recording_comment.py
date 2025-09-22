import uuid
from typing import Optional, List
from fastapi import HTTPException
from datetime import datetime
from core.supabase.client import get_supabase_client
from schemas.recording_comment import RecordingComment, RecordingCommentCreate, RecordingCommentListResponse
from utils.uuid_utils import ensure_uuid_str, ensure_uuid, normalize_uuids
from core.supabase.client import get_supabase_client

def _get_student_id_for_user(user_id: str) -> str:
    """Resolve a student's internal id from the auth user id.

    Raises 409 if the student profile does not exist (explicit rather than silent FK failure).
    (Adjust to auto-create if business rules allow.)
    """
    sb = get_supabase_client()
    resp = sb.table("students").select("id").eq("user_id", ensure_uuid_str(user_id, "user_id")).single().execute()
    if not resp.data:
        raise HTTPException(status_code=409, detail="student_profile_missing")
    return resp.data["id"]

def list_recording_comments(recording_id: str) -> RecordingCommentListResponse:
    recording_id = ensure_uuid_str(recording_id, "recording_id")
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

def create_recording_comment(payload: RecordingCommentCreate, user_id: str) -> RecordingComment:
    # Resolve student internal id from auth user id (explicit 409 if missing)
    student_id = _get_student_id_for_user(user_id)
    if payload.recording_id:
        payload.recording_id = ensure_uuid_str(payload.recording_id, "recording_id")
    if payload.parent_comment_id:
        payload.parent_comment_id = ensure_uuid_str(payload.parent_comment_id, "parent_comment_id")
    sb = get_supabase_client()
    insert_data = payload.model_dump()
    insert_data["student_id"] = student_id
    insert_data["sentiment"] = "neutral"
    insert_data["created_at"] = datetime.utcnow().isoformat()
    insert_data = normalize_uuids(insert_data)
    try:
        resp = sb.table("recording_comments").insert(insert_data).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="comment_create_failed")
    rows = resp.data or []
    if not rows:
        raise HTTPException(status_code=500, detail="comment_create_failed")
    return RecordingComment(**rows[0], replies=[])
