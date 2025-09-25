from fastapi import APIRouter, Query, Depends
from typing import Optional
from schemas.blog import BlogPost, BlogPostCreate, BlogPostUpdate, BlogListResponse
from services.blog import list_blog_posts, get_blog_post, get_blog_post_by_id, create_blog_post, update_blog_post, delete_blog_post
from security.authz import get_current_user, UserContext, require_role
from fastapi import Request
from security.authz import get_current_user as get_current_user_required

async def get_current_user_optional(request: Request) -> Optional[UserContext]:
    """Attempt to resolve current user; return None if auth header missing/invalid."""
    try:
        return await get_current_user_required(request)  # type: ignore
    except Exception:
        return None

router = APIRouter(prefix="/blog", tags=["Blog"])

@router.get("/posts", response_model=BlogListResponse)
async def list_posts(limit: int = Query(20, ge=1, le=100), cursor: Optional[str] = Query(None), include_drafts: bool = False, user: Optional[UserContext] = Depends(get_current_user_optional)):
    # Public listing; only admins can see drafts. If include_drafts requested but user not admin, silently fall back.
    status = "published"
    if include_drafts and user and user.role in ("admin", "superadmin"):
        status = "all"
    return list_blog_posts(limit=limit, cursor=cursor, status=status)

@router.get("/posts/{slug}", response_model=BlogPost)
def get_post(slug: str):
    return get_blog_post(slug)
    
@router.get("/posts/by-id/{post_id}", response_model=BlogPost, dependencies=[Depends(require_role("admin"))])
def get_post_by_id(post_id: str):
    return get_blog_post_by_id(post_id)

@router.post("/posts", response_model=BlogPost, dependencies=[Depends(require_role("admin"))])
def create_post(payload: BlogPostCreate, user: UserContext = Depends(get_current_user)):
    return create_blog_post(payload, user.user_id)

@router.patch("/posts/{post_id}", response_model=BlogPost, dependencies=[Depends(require_role("admin"))])
def update_post(post_id: str, payload: BlogPostUpdate, user: UserContext = Depends(get_current_user)):
    # Admins can edit all; (later) add author-specific rule if we enable non-admin authors
    return update_blog_post(post_id, payload, user.user_id, is_admin=True)

@router.delete("/posts/{post_id}", status_code=204, dependencies=[Depends(require_role("admin"))])
def remove_post(post_id: str, user: UserContext = Depends(get_current_user)):
    delete_blog_post(post_id, user.user_id, is_admin=True)
    return None

@router.post("/posts/{post_id}/publish", response_model=BlogPost, dependencies=[Depends(require_role("admin"))])
def publish_post(post_id: str, user: UserContext = Depends(get_current_user)):
    # Reuse update logic setting status=published
    return update_blog_post(post_id, BlogPostUpdate(status="published"), user.user_id, is_admin=True)
