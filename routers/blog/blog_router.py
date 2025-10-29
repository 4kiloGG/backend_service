from fastapi import APIRouter, Query, Depends, HTTPException, BackgroundTasks
from typing import Optional
from schemas.blog import BlogPost, BlogPostCreate, BlogPostUpdate, BlogListResponse
from schemas.blog import BlogCommentsListResponse, BlogComment, CreateBlogCommentRequest
from services.blog import list_blog_posts, get_blog_post, get_blog_post_by_id, create_blog_post, update_blog_post, delete_blog_post
from services.blog_comments import list_blog_comments, create_blog_comment, update_blog_comment, delete_blog_comment
from services.reactions import set_reaction as svc_set_reaction, remove_reaction as svc_remove_reaction, get_reaction_summary as svc_get_summary
from schemas.reactions import ReactionRequest, ReactionSummaryResponse
from security.authz import get_current_user, UserContext, require_role
from security.authz import require_min_role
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
def create_post(payload: BlogPostCreate, background_tasks: BackgroundTasks, user: UserContext = Depends(get_current_user)):
    return create_blog_post(payload, user.user_id, background_tasks=background_tasks)

@router.patch("/posts/{post_id}", response_model=BlogPost, dependencies=[Depends(require_role("admin"))])
def update_post(post_id: str, payload: BlogPostUpdate, background_tasks: BackgroundTasks, user: UserContext = Depends(get_current_user)):
    # Admins can edit all; (later) add author-specific rule if we enable non-admin authors
    return update_blog_post(post_id, payload, user.user_id, is_admin=True, background_tasks=background_tasks)

@router.delete("/posts/{post_id}", status_code=204, dependencies=[Depends(require_role("admin"))])
def remove_post(post_id: str, user: UserContext = Depends(get_current_user)):
    delete_blog_post(post_id, user.user_id, is_admin=True)
    return None

@router.post("/posts/{post_id}/publish", response_model=BlogPost, dependencies=[Depends(require_role("admin"))])
def publish_post(post_id: str, background_tasks: BackgroundTasks, user: UserContext = Depends(get_current_user)):
    # Reuse update logic setting status=published
    return update_blog_post(post_id, BlogPostUpdate(status="published"), user.user_id, is_admin=True, background_tasks=background_tasks)


# Reactions for blog posts -----------------------------------------------------
@router.put("/posts/{post_id}/reactions", response_model=ReactionSummaryResponse)
def put_blog_post_reaction(post_id: str, payload: ReactionRequest, user: UserContext = Depends(get_current_user)):
    # Existence check
    try:
        get_blog_post_by_id(post_id)
    except HTTPException as e:
        if e.status_code == 404:
            raise
        raise
    summary = svc_set_reaction(user.user_id, "blog_post", post_id, payload.reaction)
    return ReactionSummaryResponse(**summary)


@router.delete("/posts/{post_id}/reactions", response_model=ReactionSummaryResponse)
def delete_blog_post_reaction(post_id: str, user: UserContext = Depends(get_current_user)):
    # Existence check (return 404 if post missing)
    try:
        get_blog_post_by_id(post_id)
    except HTTPException as e:
        if e.status_code == 404:
            raise
        raise
    summary = svc_remove_reaction(user.user_id, "blog_post", post_id)
    return ReactionSummaryResponse(**summary)


@router.get("/posts/{post_id}/reactions", response_model=ReactionSummaryResponse)
def get_blog_post_reaction_summary(post_id: str, user: UserContext = Depends(get_current_user)):
    # Authenticated-only per requirement; presence of user enforced by dependency
    try:
        get_blog_post_by_id(post_id)
    except HTTPException as e:
        if e.status_code == 404:
            raise
        raise
    summary = svc_get_summary(user.user_id, "blog_post", post_id)
    return ReactionSummaryResponse(**summary)


# Blog comments ---------------------------------------------------------------
@router.get("/posts/{post_id}/comments", response_model=BlogCommentsListResponse, dependencies=[Depends(require_min_role("student"))])
def list_blog_comments_route(post_id: str, parent_id: Optional[str] = Query(None), cursor: Optional[str] = Query(None), limit: int = Query(50, ge=1, le=100)):
    return list_blog_comments(post_id=post_id, parent_id=parent_id, cursor=cursor, limit=limit)


@router.post("/posts/{post_id}/comments", response_model=BlogComment, dependencies=[Depends(require_min_role("student"))])
def create_blog_comment_route(post_id: str, payload: CreateBlogCommentRequest, user: UserContext = Depends(get_current_user)):
    return create_blog_comment(post_id=post_id, author_user_id=user.user_id, payload=payload)


@router.patch("/comments/{comment_id}", response_model=BlogComment, dependencies=[Depends(require_min_role("student"))])
def patch_blog_comment_route(comment_id: str, payload: CreateBlogCommentRequest, user: UserContext = Depends(get_current_user)):
    # Using UpdateBlogCommentRequest shape (body_markdown optional); accept Create schema to keep body required? We'll use Update.
    from schemas.blog import UpdateBlogCommentRequest
    upd = UpdateBlogCommentRequest(**payload.model_dump()) if isinstance(payload, CreateBlogCommentRequest) else payload
    is_admin = user.role in ("admin", "superadmin")
    return update_blog_comment(comment_id=comment_id, author_user_id=user.user_id, payload=upd, is_admin=is_admin)


@router.delete("/comments/{comment_id}", status_code=204, dependencies=[Depends(require_min_role("student"))])
def delete_blog_comment_route(comment_id: str, user: UserContext = Depends(get_current_user)):
    is_admin = user.role in ("admin", "superadmin")
    delete_blog_comment(comment_id=comment_id, author_user_id=user.user_id, is_admin=is_admin)
    return None
