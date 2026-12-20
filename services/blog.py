from typing import Optional, Tuple, List, Dict, Any
from fastapi import BackgroundTasks, HTTPException
import base64
from core.supabase.client import get_supabase_client
from schemas.blog import BlogPost, BlogPostCreate, BlogPostUpdate, BlogListResponse, ImageItem
from services.media import build_media_url
from datetime import datetime
import uuid
from utils.uuid_utils import ensure_uuid
from services.notifications.orchestrator import notification_orchestrator

CURSOR_SEP = "|"

def _collect_active_user_ids(sb, exclude: Optional[str] = None) -> List[str]:
    response = (
        sb.table("students")
        .select("user_id")
        .eq("account_verified", "active")
    )
    rows = response.execute().data or []
    user_ids = []
    for row in rows:
        uid = row.get("user_id")
        if not uid:
            continue
        if exclude and uid == exclude:
            continue
        user_ids.append(uid)
    return user_ids


def _build_blog_preview(post: BlogPost) -> str:
    if post.summary:
        base = post.summary.strip()
    else:
        base = post.body_markdown.strip()
    if len(base) <= 140:
        return base
    return f"{base[:137]}..."


def _queue_blog_publish_notification(
    sb,
    post: BlogPost,
    *,
    background_tasks: Optional[BackgroundTasks] = None,
) -> None:
    recipients = _collect_active_user_ids(sb, exclude=post.author_user_id)
    if not recipients:
        return
    preview = _build_blog_preview(post)
    notification_orchestrator.notify_blog_post_published(
        user_ids=recipients,
        post_id=post.id,
        title=post.title,
        preview=preview,
        slug=post.slug,
        delivery_mode="queued",
        background_tasks=background_tasks,
    )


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

def list_blog_posts(limit: int = 20, cursor: Optional[str] = None, status: str = "published") -> BlogListResponse:
    limit = min(max(limit, 1), 100)
    sb = get_supabase_client()
    query = sb.table("blog_posts").select("*").order("created_at", desc=True).order("id", desc=True).limit(limit + 1)
    # status semantics: 'published' (default), 'all' (admin includes drafts)
    if status == "published":
        query = query.eq("status", "published").is_("deleted_at", None)
    elif status == "all":
        query = query.is_("deleted_at", None)
    if cursor:
        created_at_val, id_val = _decode_cursor(cursor)
        query = query.lt("created_at", created_at_val)
    resp = query.execute()
    rows = resp.data or []
    items: List[BlogPost] = []
    for row in rows[:limit]:
        if row.get("hero_image_path"):
            row["hero_image_url"] = build_media_url(row["hero_image_path"])
        # ensure images list present
        if row.get("images") is None:
            row["images"] = []
        items.append(BlogPost(**row))
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = _encode_cursor(last["created_at"], last["id"])
    return BlogListResponse(items=items, next_cursor=next_cursor)

def get_blog_post(slug: str, include_drafts: bool = False) -> BlogPost:
    """A post by slug; drafts only when ``include_drafts`` (admins), else 404."""
    sb = get_supabase_client()
    # Avoid .single() because PostgREST returns 406 when zero rows which bubbles as 500.
    query = sb.table("blog_posts").select("*").eq("slug", slug).is_("deleted_at", None)
    if not include_drafts:
        query = query.eq("status", "published")
    resp = query.limit(1).execute()
    rows = resp.data or []
    if not rows:
        raise HTTPException(status_code=404, detail="blog_post_not_found")
    row = rows[0]
    if row.get("hero_image_path"):
        row["hero_image_url"] = build_media_url(row["hero_image_path"])
    if row.get("images") is None:
        row["images"] = []
    return BlogPost(**row)

def get_blog_post_by_id(post_id: str, include_drafts: bool = False) -> BlogPost:
    """A post by id; drafts only when ``include_drafts`` (admins), else 404, like ``get_blog_post``."""
    sb = get_supabase_client()
    query = sb.table("blog_posts").select("*").eq("id", post_id).is_("deleted_at", None)
    if not include_drafts:
        query = query.eq("status", "published")
    resp = query.limit(1).execute()
    rows = resp.data or []
    if not rows:
        raise HTTPException(status_code=404, detail="blog_post_not_found")
    row = rows[0]
    if row.get("hero_image_path"):
        row["hero_image_url"] = build_media_url(row["hero_image_path"])
    if row.get("images") is None:
        row["images"] = []
    return BlogPost(**row)

def _slugify(title: str) -> str:
    base = ''.join(c.lower() if c.isalnum() else '-' for c in title).strip('-')
    while '--' in base:
        base = base.replace('--', '-')
    return base[:80]

def create_blog_post(payload: BlogPostCreate, author_user_id: str, *, background_tasks: Optional[BackgroundTasks] = None) -> BlogPost:
    sb = get_supabase_client()
    slug_base = _slugify(payload.title)
    slug = slug_base
    # ensure uniqueness
    attempt = 1
    while True:
        existing = sb.table("blog_posts").select("id").eq("slug", slug).execute()
        if not existing.data:
            break
        attempt += 1
        slug = f"{slug_base}-{attempt}"
    insert_data = payload.model_dump()
    images = insert_data.get("images") or []
    # normalize images (order assignment, trim length)
    norm_images = []
    seen_paths = set()
    for idx, img in enumerate(images[:12]):
        p = (img.get("path") if isinstance(img, dict) else None) or ""
        p = p.strip()
        if not p or p in seen_paths:
            continue
        alt = (img.get("alt") if isinstance(img, dict) else None) or None
        norm_images.append({"path": p, "alt": alt, "order": len(norm_images)})
        seen_paths.add(p)
    insert_data["images"] = norm_images
    if not insert_data.get("hero_image_path") and norm_images:
        insert_data["hero_image_path"] = norm_images[0]["path"]
    insert_data["slug"] = slug
    insert_data["author_user_id"] = str(author_user_id)
    if not insert_data.get("tags"):
        insert_data["tags"] = []
    if insert_data.get("status") == "published" and not insert_data.get("published_at"):
        insert_data["published_at"] = datetime.utcnow().isoformat()
    try:
        resp = sb.table("blog_posts").insert(insert_data).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="blog_post_create_failed")
    row = resp.data[0] if isinstance(resp.data, list) and resp.data else None
    if not row:
        raise HTTPException(status_code=500, detail="blog_post_create_failed")
    if row.get("hero_image_path"):
        row["hero_image_url"] = build_media_url(row["hero_image_path"])
    if row.get("images") is None:
        row["images"] = []
    post = BlogPost(**row)

    if post.status == "published":
        try:
            _queue_blog_publish_notification(sb, post, background_tasks=background_tasks)
        except Exception:
            # fail silently; logging handled upstream if needed
            pass

    return post

def update_blog_post(
    post_id: str,
    payload: BlogPostUpdate,
    author_user_id: str,
    is_admin: bool,
    *,
    background_tasks: Optional[BackgroundTasks] = None,
) -> BlogPost:
    sb = get_supabase_client()
    # fetch to verify ownership unless admin
    current = sb.table("blog_posts").select("author_user_id, status").eq("id", post_id).single().execute()
    if not current.data:
        raise HTTPException(status_code=404, detail="blog_post_not_found")
    previously_published = current.data.get("status") == "published"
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
        for img in imgs[:12]:
            if isinstance(img, ImageItem):
                p = img.path.strip()
                alt = (img.alt or None)
            else:
                p = (img.get("path") if isinstance(img, dict) else "").strip()
                alt = (img.get("alt") if isinstance(img, dict) else None) or None
            if not p or p in seen_paths:
                continue
            norm_images.append({"path": p, "alt": alt, "order": len(norm_images)})
            seen_paths.add(p)
        update_data["images"] = norm_images
        # auto hero fallback if none explicitly provided in update
        if "hero_image_path" not in update_data and norm_images:
            update_data["hero_image_path"] = norm_images[0]["path"]
    # publish handling
    if update_data.get("status") == "published":
        update_data["published_at"] = datetime.utcnow().isoformat()
    try:
        resp = sb.table("blog_posts").update(update_data).eq("id", post_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="blog_post_update_failed")
    rows = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    if not rows:
        raise HTTPException(status_code=500, detail="blog_post_update_failed")
    row = rows[0]
    if row.get("hero_image_path"):
        row["hero_image_url"] = build_media_url(row["hero_image_path"])
    if row.get("images") is None:
        row["images"] = []
    post = BlogPost(**row)

    if post.status == "published" and not previously_published:
        try:
            _queue_blog_publish_notification(sb, post, background_tasks=background_tasks)
        except Exception:
            pass

    return post

def delete_blog_post(post_id: str, author_user_id: str, is_admin: bool) -> None:


    sb = get_supabase_client()
    current = sb.table("blog_posts").select("author_user_id, deleted_at").eq("id", post_id).limit(1).execute()
    rows = current.data or []
    if not rows:
        raise HTTPException(status_code=404, detail="blog_post_not_found")
    row = rows[0]
    if row.get("deleted_at"):
        raise HTTPException(status_code=404, detail="blog_post_not_found")
    if (row.get("author_user_id") != author_user_id) and not is_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    try:
        sb.table("blog_posts").update({"deleted_at": datetime.utcnow().isoformat()}).eq("id", post_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="blog_post_delete_failed")
