from fastapi import APIRouter, Query, Depends, HTTPException
from typing import Optional
from schemas.forum import (
    ForumPost, ForumPostCreate, ForumPostUpdate, ForumPostListResponse,
    ForumComment, ForumCommentCreate, ForumCommentUpdate, ForumCommentListResponse
)
from services.forum import (
    list_forum_posts, get_forum_post, create_forum_post, update_forum_post, delete_forum_post,
    list_forum_comments, create_forum_comment, update_forum_comment, delete_forum_comment
)
from security.authz import get_current_user, UserContext, require_min_role
from services.reactions import set_reaction as svc_set_reaction, remove_reaction as svc_remove_reaction, get_reaction_summary as svc_get_summary
from schemas.reactions import ReactionRequest, ReactionSummaryResponse

router = APIRouter(prefix="/forum", tags=["Forum"])


def _is_admin(user: UserContext) -> bool:
    # superadmin ranks above admin, so it can moderate any post or comment.
    return user.role in ("admin", "superadmin")

@router.get("/posts", response_model=ForumPostListResponse)
def list_posts(limit: int = Query(20, ge=1, le=100), cursor: Optional[str] = Query(None), category: Optional[str] = Query(None)):
    return list_forum_posts(limit=limit, cursor=cursor, category=category)

@router.get("/posts/{post_id}", response_model=ForumPost)
def get_post(post_id: str):
    return get_forum_post(post_id)

@router.post("/posts", response_model=ForumPost, dependencies=[Depends(require_min_role("student"))])
def create_post(payload: ForumPostCreate, user: UserContext = Depends(get_current_user)):
    return create_forum_post(payload, user.user_id)

@router.patch("/posts/{post_id}", response_model=ForumPost, dependencies=[Depends(require_min_role("student"))])
def update_post(post_id: str, payload: ForumPostUpdate, user: UserContext = Depends(get_current_user)):
    return update_forum_post(post_id, payload, user.user_id, is_admin=_is_admin(user))

@router.delete("/posts/{post_id}", status_code=204, dependencies=[Depends(require_min_role("student"))])
def delete_post(post_id: str, user: UserContext = Depends(get_current_user)):
    delete_forum_post(post_id, user.user_id, is_admin=_is_admin(user))
    return None

@router.get("/posts/{post_id}/comments", response_model=ForumCommentListResponse)
def list_comments(post_id: str, limit: int = Query(50, ge=1, le=100), cursor: Optional[str] = Query(None), parent_id: Optional[str] = Query(None)):
    return list_forum_comments(post_id=post_id, limit=limit, cursor=cursor, parent_id=parent_id)

@router.post("/posts/{post_id}/comments", response_model=ForumComment, dependencies=[Depends(require_min_role("student"))])
def create_comment(post_id: str, payload: ForumCommentCreate, user: UserContext = Depends(get_current_user)):
    # ensure payload.post_id matches path for safety
    if payload.post_id != post_id:
        raise HTTPException(status_code=400, detail="post_id_mismatch")
    return create_forum_comment(payload, user.user_id)

@router.patch("/comments/{comment_id}", response_model=ForumComment, dependencies=[Depends(require_min_role("student"))])
def update_comment(comment_id: str, payload: ForumCommentUpdate, user: UserContext = Depends(get_current_user)):
    return update_forum_comment(comment_id, payload, user.user_id, is_admin=_is_admin(user))

@router.delete("/comments/{comment_id}", status_code=204, dependencies=[Depends(require_min_role("student"))])
def delete_comment(comment_id: str, user: UserContext = Depends(get_current_user)):
    delete_forum_comment(comment_id, user.user_id, is_admin=_is_admin(user))
    return None


# Reactions for forum posts -----------------------------------------------------
@router.put("/posts/{post_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_min_role("student"))])
def put_forum_post_reaction(post_id: str, payload: ReactionRequest, user: UserContext = Depends(get_current_user)):
    # Ensure post exists
    try:
        get_forum_post(post_id)
    except HTTPException as e:
        if e.status_code == 404:
            raise
        raise
    summary = svc_set_reaction(user.user_id, "forum_post", post_id, payload.reaction)
    return ReactionSummaryResponse(**summary)


@router.delete("/posts/{post_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_min_role("student"))])
def delete_forum_post_reaction(post_id: str, user: UserContext = Depends(get_current_user)):
    try:
        get_forum_post(post_id)
    except HTTPException as e:
        if e.status_code == 404:
            raise
        raise
    summary = svc_remove_reaction(user.user_id, "forum_post", post_id)
    return ReactionSummaryResponse(**summary)


@router.get("/posts/{post_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_min_role("student"))])
def get_forum_post_reaction_summary(post_id: str, user: UserContext = Depends(get_current_user)):
    try:
        get_forum_post(post_id)
    except HTTPException as e:
        if e.status_code == 404:
            raise
        raise
    summary = svc_get_summary(user.user_id, "forum_post", post_id)
    return ReactionSummaryResponse(**summary)


# Reactions for forum comments --------------------------------------------------
@router.put("/comments/{comment_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_min_role("student"))])
def put_forum_comment_reaction(comment_id: str, payload: ReactionRequest, user: UserContext = Depends(get_current_user)):
    # Existence check: fetch comment by id via list API workaround
    # Prefer direct service method if available in future
    from core.supabase.client import get_supabase_client
    sb = get_supabase_client()
    row = sb.table("forum_comments").select("id").eq("id", comment_id).limit(1).execute().data
    if not row:
        raise HTTPException(status_code=404, detail="forum_comment_not_found")
    summary = svc_set_reaction(user.user_id, "forum_comment", comment_id, payload.reaction)
    return ReactionSummaryResponse(**summary)


@router.delete("/comments/{comment_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_min_role("student"))])
def delete_forum_comment_reaction(comment_id: str, user: UserContext = Depends(get_current_user)):
    from core.supabase.client import get_supabase_client
    sb = get_supabase_client()
    row = sb.table("forum_comments").select("id").eq("id", comment_id).limit(1).execute().data
    if not row:
        raise HTTPException(status_code=404, detail="forum_comment_not_found")
    summary = svc_remove_reaction(user.user_id, "forum_comment", comment_id)
    return ReactionSummaryResponse(**summary)


@router.get("/comments/{comment_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_min_role("student"))])
def get_forum_comment_reaction_summary(comment_id: str, user: UserContext = Depends(get_current_user)):
    from core.supabase.client import get_supabase_client
    sb = get_supabase_client()
    row = sb.table("forum_comments").select("id").eq("id", comment_id).limit(1).execute().data
    if not row:
        raise HTTPException(status_code=404, detail="forum_comment_not_found")
    summary = svc_get_summary(user.user_id, "forum_comment", comment_id)
    return ReactionSummaryResponse(**summary)
