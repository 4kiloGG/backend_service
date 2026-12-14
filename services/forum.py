import uuid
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
from services.notifications.orchestrator import notification_orchestrator
def _get_user_name(sb, user_id: str) -> str:
    try:
        resp = (
            sb.table("students")
            .select("first_name,last_name")
            .eq("user_id", user_id)
            .single()
            .execute()
        )
    except Exception:
        return "Someone"

    row = resp.data or {}
    first = (row.get("first_name") or "").strip()
    last = (row.get("last_name") or "").strip()
    if first and last:
        return f"{first} {last}".strip()
    return first or last or "Someone"


def _preview(text: str, limit: int = 140) -> str:
    stripped = (text or "").strip()
    if len(stripped) <= limit:
        return stripped
    return f"{stripped[:limit - 3]}..."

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
        # Tiebreak on id so rows with the same created_at are not skipped or repeated
        query = query.or_(
            f"created_at.lt.{created_at_val},and(created_at.eq.{created_at_val},id.lt.{id_val})"
        )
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
    data["author_user_id"] = str(author_user_id)
    try:
        resp = sb.table("forum_posts").insert(data).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="forum_post_create_failed")
    row = resp.data[0] if isinstance(resp.data, list) and resp.data else None
    if not row:
        raise HTTPException(status_code=500, detail="forum_post_create_failed")
    if row.get("images") is None:
        row["images"] = []
    return ForumPost(**row)

def update_forum_post(post_id: str, payload: ForumPostUpdate, author_user_id: str, is_admin: bool) -> ForumPost:
    sb = get_supabase_client()
    rows = (
        sb.table("forum_posts")
        .select("author_user_id,locked")
        .eq("id", post_id)
        .is_("deleted_at", None)
        .limit(1)
        .execute()
        .data or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="forum_post_not_found")
    current = rows[0]
    if current.get("locked") and not is_admin:
        raise HTTPException(status_code=423, detail="post_locked")
    if (current.get("author_user_id") != author_user_id) and not is_admin:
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
    sb = get_supabase_client()
    rows = (
        sb.table("forum_posts")
        .select("author_user_id")
        .eq("id", post_id)
        .is_("deleted_at", None)
        .limit(1)
        .execute()
        .data or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="forum_post_not_found")
    current = rows[0]
    if (current.get("author_user_id") != author_user_id) and not is_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    try:
        sb.table("forum_posts").update({"deleted_at": datetime.utcnow().isoformat()}).eq("id", post_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="forum_post_delete_failed")

def list_forum_comments(post_id: str, limit: int = 50, cursor: Optional[str] = None, parent_id: Optional[str] = None) -> ForumCommentListResponse:
    limit = min(max(limit, 1), 100)
    sb = get_supabase_client()
    q = sb.table("forum_comments").select("id,post_id,parent_id,depth,body_markdown,author_user_id,created_at,updated_at").eq("post_id", post_id).is_("deleted_at", None)
    if parent_id is None:
        q = q.is_("parent_id", None)
    else:
        q = q.eq("parent_id", parent_id)
    if cursor:
        # We moved to descending cursor like other comment systems
        created_at_val, id_val = _decode_cursor(cursor)
        q = q.or_(
            f"created_at.lt.{created_at_val},and(created_at.eq.{created_at_val},id.lt.{id_val})"
        )
    resp = q.order("created_at", desc=True).order("id", desc=True).limit(limit + 1).execute()
    rows = resp.data or []
    has_more = len(rows) > limit
    if has_more:
        last = rows[limit - 1]
        next_cursor = _encode_cursor(last["created_at"], last["id"])
        rows = rows[:limit]
    else:
        next_cursor = None

    # Compute reply counts
    ids = [r["id"] for r in rows]
    reply_counts = {cid: 0 for cid in ids}
    if ids:
        r2 = sb.table("forum_comments").select("parent_id").in_("parent_id", ids).is_("deleted_at", None).execute()
        for rr in r2.data or []:
            pid = rr.get("parent_id")
            if pid in reply_counts:
                reply_counts[pid] += 1

    comments: List[ForumComment] = []
    for r in rows:
        comments.append(ForumComment(
            id=r["id"],
            post_id=r["post_id"],
            parent_id=r.get("parent_id"),
            depth=r["depth"],
            body_markdown=r["body_markdown"],
            author_user_id=r["author_user_id"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
            reply_count=reply_counts.get(r["id"], 0),
        ))
    comments = sorted(comments, key=lambda c: c.created_at)
    return ForumCommentListResponse(comments=comments, next_cursor=next_cursor, has_more=has_more)

def create_forum_comment(payload: ForumCommentCreate, author_user_id: str) -> ForumComment:
    sb = get_supabase_client()
    # validate post exists (limit(1): .single() raises on 0 rows instead of returning empty)
    post_rows = (
        sb.table("forum_posts")
        .select("locked,author_user_id,title")
        .eq("id", payload.post_id)
        .is_("deleted_at", None)
        .limit(1)
        .execute()
        .data or []
    )
    if not post_rows:
        raise HTTPException(status_code=404, detail="forum_post_not_found")
    post_row = post_rows[0]
    if post_row.get("locked"):
        raise HTTPException(status_code=423, detail="post_locked")
    depth = 0
    if payload.parent_id:
        parent_rows = sb.table("forum_comments").select("depth").eq("id", payload.parent_id).limit(1).execute().data or []
        if not parent_rows:
            raise HTTPException(status_code=400, detail="invalid_parent_comment")
        depth = (parent_rows[0].get("depth") or 0) + 1
        if depth > 4:
            raise HTTPException(status_code=400, detail="max_depth_exceeded")
    insert_data = payload.model_dump()
    
    insert_data["author_user_id"] = author_user_id
    insert_data["depth"] = depth
    try:
        resp = sb.table("forum_comments").insert(insert_data).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="forum_comment_create_failed")
    row = resp.data[0] if isinstance(resp.data, list) and resp.data else None
    if not row:
        raise HTTPException(status_code=500, detail="forum_comment_create_failed")
    comment = ForumComment(**row)

    try:
        commenter_name = _get_user_name(sb, author_user_id)
        post_author = post_row.get("author_user_id")
        if post_author and post_author != author_user_id:
            notification_orchestrator.notify_forum_comment(
                post_author_id=post_author,
                commenter_name=commenter_name,
                topic_id=comment.post_id,
                topic_title=post_row.get("title") or "Forum Post",
                comment_id=comment.id,
                comment_preview=_preview(comment.body_markdown),
            )

        parent_author = None
        if payload.parent_id:
            try:
                parent_resp = (
                    sb.table("forum_comments")
                    .select("author_user_id")
                    .eq("id", payload.parent_id)
                    .single()
                    .execute()
                )
                parent_author = parent_resp.data.get("author_user_id") if parent_resp.data else None
            except Exception:
                parent_author = None
        if parent_author and parent_author not in {author_user_id, post_author}:
            notification_orchestrator.notify_forum_reply(
                comment_author_id=parent_author,
                replier_name=commenter_name,
                topic_id=comment.post_id,
                reply_id=comment.id,
                reply_preview=_preview(comment.body_markdown),
            )
    except Exception:
        pass

    return comment

def update_forum_comment(comment_id: str, payload: ForumCommentUpdate, author_user_id: str, is_admin: bool) -> ForumComment:
    sb = get_supabase_client()
    rows = (
        sb.table("forum_comments")
        .select("author_user_id")
        .eq("id", comment_id)
        .is_("deleted_at", None)
        .limit(1)
        .execute()
        .data or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="forum_comment_not_found")
    current = rows[0]
    if (current.get("author_user_id") != author_user_id) and not is_admin:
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
    sb = get_supabase_client()
    rows = (
        sb.table("forum_comments")
        .select("author_user_id")
        .eq("id", comment_id)
        .is_("deleted_at", None)
        .limit(1)
        .execute()
        .data or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="forum_comment_not_found")
    current = rows[0]
    if (current.get("author_user_id") != author_user_id) and not is_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    try:
        sb.table("forum_comments").update({"deleted_at": datetime.utcnow().isoformat()}).eq("id", comment_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="forum_comment_delete_failed")
