from fastapi import APIRouter, Query, Depends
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

router = APIRouter(prefix="/forum", tags=["Forum"])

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
    return update_forum_post(post_id, payload, user.user_id, is_admin=(user.role == 'admin'))

@router.delete("/posts/{post_id}", status_code=204, dependencies=[Depends(require_min_role("student"))])
def delete_post(post_id: str, user: UserContext = Depends(get_current_user)):
    delete_forum_post(post_id, user.user_id, is_admin=(user.role == 'admin'))
    return None

@router.get("/posts/{post_id}/comments", response_model=ForumCommentListResponse)
def list_comments(post_id: str, limit: int = Query(50, ge=1, le=100), cursor: Optional[str] = Query(None)):
    return list_forum_comments(post_id=post_id, limit=limit, cursor=cursor)

@router.post("/posts/{post_id}/comments", response_model=ForumComment, dependencies=[Depends(require_min_role("student"))])
def create_comment(post_id: str, payload: ForumCommentCreate, user: UserContext = Depends(get_current_user)):
    # ensure payload.post_id matches path for safety
    if payload.post_id != post_id:
        raise ValueError("post_id_mismatch")
    return create_forum_comment(payload, user.user_id)

@router.patch("/comments/{comment_id}", response_model=ForumComment, dependencies=[Depends(require_min_role("student"))])
def update_comment(comment_id: str, payload: ForumCommentUpdate, user: UserContext = Depends(get_current_user)):
    return update_forum_comment(comment_id, payload, user.user_id, is_admin=(user.role == 'admin'))

@router.delete("/comments/{comment_id}", status_code=204, dependencies=[Depends(require_min_role("student"))])
def delete_comment(comment_id: str, user: UserContext = Depends(get_current_user)):
    delete_forum_comment(comment_id, user.user_id, is_admin=(user.role == 'admin'))
    return None
