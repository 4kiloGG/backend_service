from typing import Optional, List
from fastapi import HTTPException
from core.supabase.client import get_supabase_client
from schemas.blog import BlogCommentsListResponse, BlogComment, CreateBlogCommentRequest, UpdateBlogCommentRequest
from services.authors import add_author_names
from services.blog import get_blog_post_by_id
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


def list_blog_comments(post_id: str, parent_id: Optional[str] = None, cursor: Optional[str] = None, limit: int = 50, include_drafts: bool = False) -> BlogCommentsListResponse:
    limit = min(max(limit, 1), 100)
    sb = get_supabase_client()
    # Verify post exists (avoid leaking by timing differences)
    try:
        get_blog_post_by_id(post_id, include_drafts=include_drafts)
    except HTTPException as e:
        if e.status_code == 404:
            raise
        raise

    q = sb.table("blog_comments").select("id,post_id,author_user_id,body_markdown,created_at,updated_at,parent_id").eq("post_id", post_id).eq("is_deleted", False)
    if parent_id is None:
        q = q.is_("parent_id", None)
    else:
        q = q.eq("parent_id", parent_id)
    if cursor:
        q = q.lt("created_at", cursor)
    resp = q.order("created_at", desc=True).limit(limit + 1).execute()
    rows = resp.data or []
    has_more = len(rows) > limit
    if has_more:
        next_cursor = rows[limit - 1]["created_at"]
        rows = rows[:limit]
    else:
        next_cursor = None

    # reply_count aggregation
    ids = [r["id"] for r in rows]
    counts = {cid: 0 for cid in ids}
    if ids:
        r2 = sb.table("blog_comments").select("parent_id").in_("parent_id", ids).eq("is_deleted", False).execute()
        for rr in r2.data or []:
            pid = rr.get("parent_id")
            if pid in counts:
                counts[pid] += 1

    comments: List[BlogComment] = []
    for r in rows:
        comments.append(BlogComment(
            id=r["id"],
            post_id=r["post_id"],
            author_user_id=r["author_user_id"],
            body_markdown=r["body_markdown"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
            parent_id=r.get("parent_id"),
            reply_count=counts.get(r["id"], 0),
        ))
    comments = sorted(comments, key=lambda c: c.created_at)
    return BlogCommentsListResponse(comments=add_author_names(sb, comments), next_cursor=next_cursor, has_more=has_more)


def create_blog_comment(post_id: str, author_user_id: str, payload: CreateBlogCommentRequest, include_drafts: bool = False) -> BlogComment:
    # Verify post exists and capture metadata
    try:
        post = get_blog_post_by_id(post_id, include_drafts=include_drafts)
    except HTTPException as e:
        if e.status_code == 404:
            raise
        raise
    sb = get_supabase_client()
    insert_data = {
        "post_id": post_id,
        "author_user_id": author_user_id,
        "body_markdown": payload.body_markdown,
        "parent_id": payload.parent_id,
    }
    try:
        resp = sb.table("blog_comments").insert(insert_data).execute()
        row = resp.data[0] if isinstance(resp.data, list) and resp.data else None
    except Exception:
        row = None
    if not row:
        raise HTTPException(status_code=500, detail="blog_comment_create_failed")
    comment = BlogComment(
        id=row["id"],
        post_id=row["post_id"],
        author_user_id=row["author_user_id"],
        body_markdown=row["body_markdown"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        parent_id=row.get("parent_id"),
        reply_count=0,
    )
    add_author_names(sb, [comment])
    try:
        commenter_name = _get_user_name(sb, author_user_id)
        if post.author_user_id != author_user_id:
            notification_orchestrator.notify_blog_comment(
                post_author_id=post.author_user_id,
                commenter_name=commenter_name,
                post_slug=post.slug,
                post_title=post.title,
                comment_id=comment.id,
                comment_preview=_preview(comment.body_markdown),
            )

        if payload.parent_id:
            try:
                parent_resp = (
                    sb.table("blog_comments")
                    .select("author_user_id")
                    .eq("id", payload.parent_id)
                    .single()
                    .execute()
                )
                parent_author = parent_resp.data.get("author_user_id") if parent_resp.data else None
            except Exception:
                parent_author = None
            if parent_author and parent_author not in {author_user_id, post.author_user_id}:
                notification_orchestrator.notify_blog_comment_reply(
                    comment_author_id=parent_author,
                    replier_name=commenter_name,
                    post_slug=post.slug,
                    post_title=post.title,
                    comment_id=comment.id,
                    reply_preview=_preview(comment.body_markdown),
                )
    except Exception:
        pass

    return comment


def update_blog_comment(comment_id: str, author_user_id: str, payload: UpdateBlogCommentRequest, is_admin: bool) -> BlogComment:
    sb = get_supabase_client()
    # Fetch current state to verify permissions
    cur_resp = sb.table("blog_comments").select("author_user_id,is_deleted,post_id,body_markdown,created_at,updated_at,parent_id").eq("id", comment_id).limit(1).execute()
    cur = (cur_resp.data or [])
    if not cur:
        raise HTTPException(status_code=404, detail="blog_comment_not_found")
    row0 = cur[0]
    if row0.get("is_deleted"):
        raise HTTPException(status_code=404, detail="blog_comment_not_found")
    if (row0.get("author_user_id") != author_user_id) and not is_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    data = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not data:
        # No updates; return current state as BlogComment
        return add_author_names(sb, [BlogComment(
            id=comment_id,
            post_id=row0["post_id"],
            author_user_id=row0["author_user_id"],
            body_markdown=row0["body_markdown"],
            created_at=row0["created_at"],
            updated_at=row0["updated_at"],
            parent_id=row0.get("parent_id"),
            reply_count=0,
        )])[0]
    try:
        upd = sb.table("blog_comments").update(data).eq("id", comment_id).execute()
        upd_row = upd.data[0] if isinstance(upd.data, list) and upd.data else None
    except Exception:
        upd_row = None
    if not upd_row:
        raise HTTPException(status_code=500, detail="blog_comment_update_failed")
    return add_author_names(sb, [BlogComment(
        id=comment_id,
        post_id=upd_row["post_id"],
        author_user_id=upd_row["author_user_id"],
        body_markdown=upd_row["body_markdown"],
        created_at=upd_row["created_at"],
        updated_at=upd_row["updated_at"],
        parent_id=upd_row.get("parent_id"),
        reply_count=0,
    )])[0]


def delete_blog_comment(comment_id: str, author_user_id: str, is_admin: bool) -> None:
    sb = get_supabase_client()
    cur_resp = sb.table("blog_comments").select("author_user_id,is_deleted").eq("id", comment_id).limit(1).execute()
    cur = (cur_resp.data or [])
    if not cur:
        raise HTTPException(status_code=404, detail="blog_comment_not_found")
    row0 = cur[0]
    if row0.get("is_deleted"):
        return None
    if (row0.get("author_user_id") != author_user_id) and not is_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    try:
        sb.table("blog_comments").update({"is_deleted": True}).eq("id", comment_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="blog_comment_delete_failed")
    return None
