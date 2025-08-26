from fastapi import APIRouter, Query, Depends
from typing import Optional
from schemas.blog import BlogPost, BlogPostCreate, BlogPostUpdate, BlogListResponse
from services.blog import list_blog_posts, get_blog_post, create_blog_post, update_blog_post
from security.authz import get_current_user, UserContext, require_role

router = APIRouter(prefix="/blog", tags=["Blog"])

@router.get("/posts", response_model=BlogListResponse)
def list_posts(limit: int = Query(20, ge=1, le=100), cursor: Optional[str] = Query(None)):
    return list_blog_posts(limit=limit, cursor=cursor)

@router.get("/posts/{slug}", response_model=BlogPost)
def get_post(slug: str):
    return get_blog_post(slug)

@router.post("/posts", response_model=BlogPost, dependencies=[Depends(require_role("admin"))])
def create_post(payload: BlogPostCreate, user: UserContext = Depends(get_current_user)):
    return create_blog_post(payload, user.user_id)

@router.patch("/posts/{post_id}", response_model=BlogPost, dependencies=[Depends(require_role("admin"))])
def update_post(post_id: str, payload: BlogPostUpdate, user: UserContext = Depends(get_current_user)):
    # Admins can edit all; (later) add author-specific rule if we enable non-admin authors
    return update_blog_post(post_id, payload, user.user_id, is_admin=True)
