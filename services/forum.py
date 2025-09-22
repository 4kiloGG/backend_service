import uuid
from utils.uuid_utils import ensure_uuid, ensure_uuid_str, normalize_uuids
from typing import Optional, Tuple, List
from fastapi import HTTPException
import base64
from datetime import datetime
from core.supabase.client import get_supabase_client
from schemas.forum import (
    ForumPost, ForumPostCreate, ForumPostUpdate,
    ForumComment, ForumCommentCreate, ForumCommentUpdate,
    ForumPostListResponse, ForumCommentListResponse, ImageItem
)
from services.media import build_media_url

CURSOR_SEP = "|"

def _encode_cursor(created_at: str, id_: str) -> str:
    raw = f"{created_at}{CURSOR_SEP}{id_}".encode()
    return base64.urlsafe_b64encode(raw).decode()

def _decode_cursor(cursor: str) -> Tuple[str, str]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        created_at, id_ = raw.split(CURSOR_SEP, 1)
        return created_at, id_
    except Exception:
        raise HTTPException(status_code=400, detail="invalid cursor")

def list_forum_posts(limit: int = 20, cursor: Optional[str] = None, category: Optional[str] = None) -> ForumPostListResponse:
    limit = min(max(limit, 1), 100)
    sb = get_supabase_client()
    query = sb.table("forum_posts").select("*").order("created_at", desc=True).order("id", desc=True).limit(limit + 1).is_("deleted_at", None)
    if category:
        query = query.eq("category", category)
    if cursor:
        created_at_val, id_val = _decode_cursor(cursor)
        query = query.lt("created_at", created_at_val)
    resp = query.execute()
    rows = resp.data or []
    items: List[ForumPost] = []
    for row in rows[:limit]:
        if row.get("images") is None:
            row["images"] = []
        items.append(ForumPost(**row))
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = _encode_cursor(last["created_at"], last["id"])
    return ForumPostListResponse(items=items, next_cursor=next_cursor)


def get_forum_post(post_id: str) -> ForumPost:
    # Validate UUID before querying to avoid Postgres 22P02 error
    post_id = ensure_uuid_str(post_id, "forum_post_id")
    sb = get_supabase_client()
    resp = sb.table("forum_posts").select("*").eq("id", post_id).is_("deleted_at", None).limit(1).execute()
    rows = resp.data or []
    if not rows:
        raise HTTPException(status_code=404, detail="forum_post_not_found")
    row = rows[0]
    if row.get("images") is None:
        row["images"] = []
    return ForumPost(**row)

def create_forum_post(payload: ForumPostCreate, author_user_id: str) -> ForumPost:
    # author_user_id = ensure_uuid(author_user_id, "author_user_id")
    sb = get_supabase_client()
    data = payload.model_dump()
    if not data.get("tags"):
        data["tags"] = []
    imgs = data.get("images") or []
    norm_images = []
    seen_paths = set()
    for img in imgs[:6]:
        if isinstance(img, ImageItem):
            p = img.path.strip(); alt = (img.alt or None)
        else:
            p = (img.get("path") if isinstance(img, dict) else "").strip(); alt = (img.get("alt") if isinstance(img, dict) else None) or None
        if not p or p in seen_paths:
            continue
        norm_images.append({"path": p, "alt": alt, "order": len(norm_images)})
        seen_paths.add(p)
    data["images"] = norm_images
    data["author_user_id"] = author_user_id
    try:
        resp = sb.table("forum_posts").insert(data).execute()
    except Exception as e:
        print("DEBUG EXCEPTION in forum_post_create, e:", e)
        raise HTTPException(status_code=500, detail="forum_post_create_failed")
    row = resp.data[0] if isinstance(resp.data, list) and resp.data else None
    if not row:
        raise HTTPException(status_code=500, detail="forum_post_create_failed")
    if row.get("images") is None:
        row["images"] = []
    return ForumPost(**row)

def update_forum_post(post_id: str, payload: ForumPostUpdate, author_user_id: str, is_admin: bool) -> ForumPost:
    post_id = ensure_uuid_str(post_id, "forum_post_id")
    author_user_id = ensure_uuid_str(author_user_id, "author_user_id")
    sb = get_supabase_client()
    current = sb.table("forum_posts").select("author_user_id, locked").eq("id", post_id).single().execute()
    if not current.data:
        raise HTTPException(status_code=404, detail="forum_post_not_found")
    if current.data.get("locked") and not is_admin:
        raise HTTPException(status_code=423, detail="post_locked")
    if (current.data.get("author_user_id") != author_user_id) and not is_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    update_data = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="no_fields_to_update")
    if "tags" in update_data and update_data["tags"] is None:
        update_data["tags"] = []
    if "images" in update_data:
        imgs = update_data.get("images") or []
        norm_images = []
        seen_paths = set()
        for img in imgs[:6]:
            if isinstance(img, ImageItem):
                p = img.path.strip(); alt = (img.alt or None)
            else:
                p = (img.get("path") if isinstance(img, dict) else "").strip(); alt = (img.get("alt") if isinstance(img, dict) else None) or None
            if not p or p in seen_paths:
                continue
            norm_images.append({"path": p, "alt": alt, "order": len(norm_images)})
            seen_paths.add(p)
        update_data["images"] = norm_images
    try:
        resp = sb.table("forum_posts").update(update_data).eq("id", post_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="forum_post_update_failed")
    rows = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    if not rows:
        raise HTTPException(status_code=500, detail="forum_post_update_failed")
    row = rows[0]
    if row.get("images") is None:
        row["images"] = []
    return ForumPost(**row)

def delete_forum_post(post_id: str, author_user_id: str, is_admin: bool) -> None:
    post_id = ensure_uuid_str(post_id, "forum_post_id")
    author_user_id = ensure_uuid_str(author_user_id, "author_user_id")
    sb = get_supabase_client()
    current = sb.table("forum_posts").select("author_user_id").eq("id", post_id).single().execute()
    if not current.data:
        raise HTTPException(status_code=404, detail="forum_post_not_found")
    if (current.data.get("author_user_id") != author_user_id) and not is_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    try:
        sb.table("forum_posts").update({"deleted_at": datetime.utcnow().isoformat()}).eq("id", post_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="forum_post_delete_failed")

def list_forum_comments(post_id: str, limit: int = 50, cursor: Optional[str] = None) -> ForumCommentListResponse:
    post_id = ensure_uuid_str(post_id, "forum_post_id")
    limit = min(max(limit, 1), 100)
    sb = get_supabase_client()
    query = sb.table("forum_comments").select("*").eq("post_id", post_id).is_("deleted_at", None).order("created_at", asc=True).order("id", asc=True).limit(limit + 1)
    if cursor:
        created_at_val, id_val = _decode_cursor(cursor)
        query = query.gt("created_at", created_at_val)
    resp = query.execute()
    rows = resp.data or []
    items: List[ForumComment] = []
    for row in rows[:limit]:
        items.append(ForumComment(**row))
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = _encode_cursor(last["created_at"], last["id"])
    return ForumCommentListResponse(items=items, next_cursor=next_cursor)

def create_forum_comment(payload: ForumCommentCreate, author_user_id: str) -> ForumComment:
    # author_user_id = ensure_uuid(author_user_id, "author_user_id")
    if payload.post_id:
        payload.post_id = ensure_uuid_str(payload.post_id, "forum_post_id")
    if payload.parent_comment_id:
        payload.parent_comment_id = ensure_uuid_str(payload.parent_comment_id, "parent_comment_id")
    sb = get_supabase_client()
    # validate post exists
    post = sb.table("forum_posts").select("locked").eq("id", payload.post_id).single().execute()
    if not post.data:
        raise HTTPException(status_code=404, detail="forum_post_not_found")
    if post.data.get("locked"):
        raise HTTPException(status_code=423, detail="post_locked")
    depth = 0
    if payload.parent_comment_id:
        parent = sb.table("forum_comments").select("depth").eq("id", payload.parent_comment_id).single().execute()
        if not parent.data:
            raise HTTPException(status_code=400, detail="invalid_parent_comment")
        depth = (parent.data.get("depth") or 0) + 1
        if depth > 4:
            raise HTTPException(status_code=400, detail="max_depth_exceeded")
    insert_data = normalize_uuids(payload.model_dump())
    insert_data["author_user_id"] = author_user_id
    insert_data["depth"] = depth
    try:
        resp = sb.table("forum_comments").insert(insert_data).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="forum_comment_create_failed")
    row = resp.data[0] if isinstance(resp.data, list) and resp.data else None
    if not row:
        raise HTTPException(status_code=500, detail="forum_comment_create_failed")
    return ForumComment(**row)

def update_forum_comment(comment_id: str, payload: ForumCommentUpdate, author_user_id: str, is_admin: bool) -> ForumComment:
    comment_id = ensure_uuid_str(comment_id, "forum_comment_id")
    author_user_id = ensure_uuid_str(author_user_id, "author_user_id")
    sb = get_supabase_client()
    current = sb.table("forum_comments").select("author_user_id").eq("id", comment_id).single().execute()
    if not current.data:
        raise HTTPException(status_code=404, detail="forum_comment_not_found")
    if (current.data.get("author_user_id") != author_user_id) and not is_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    update_data = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="no_fields_to_update")
    try:
        resp = sb.table("forum_comments").update(update_data).eq("id", comment_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="forum_comment_update_failed")
    rows = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    if not rows:
        raise HTTPException(status_code=500, detail="forum_comment_update_failed")
    return ForumComment(**rows[0])

def delete_forum_comment(comment_id: str, author_user_id: str, is_admin: bool) -> None:
    comment_id = ensure_uuid_str(comment_id, "forum_comment_id")
    author_user_id = ensure_uuid_str(author_user_id, "author_user_id")
    sb = get_supabase_client()
    current = sb.table("forum_comments").select("author_user_id").eq("id", comment_id).single().execute()
    if not current.data:
        raise HTTPException(status_code=404, detail="forum_comment_not_found")
    if (current.data.get("author_user_id") != author_user_id) and not is_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    try:
        sb.table("forum_comments").update({"deleted_at": datetime.utcnow().isoformat()}).eq("id", comment_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="forum_comment_delete_failed")
