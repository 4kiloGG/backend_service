from typing import Optional

from fastapi import APIRouter, Depends, Query

from schemas.repeat_requests import (
    CreateRepeatRequestPayload,
    DecideRepeatRequestPayload,
    DecideRepeatRequestResponse,
    RepeatRequestItem,
    RepeatRequestListResponse,
    RepeatRequestStatus,
)
from security.authz import UserContext, get_current_user, require_role
from services.repeat_requests import (
    cancel_repeat_request,
    create_repeat_request,
    decide_repeat_request,
    list_my_repeat_requests,
    list_repeat_requests_admin,
)

router = APIRouter(tags=["Repeat Requests"])


@router.post("/repeat-requests", response_model=RepeatRequestItem)
def create_repeat_request_route(
    payload: CreateRepeatRequestPayload,
    user: UserContext = Depends(get_current_user),
):
    return create_repeat_request(user.user_id, payload)


@router.get("/repeat-requests/me", response_model=RepeatRequestListResponse)
def list_my_repeat_requests_route(user: UserContext = Depends(get_current_user)):
    return list_my_repeat_requests(user.user_id)


@router.post("/repeat-requests/{request_id}/cancel", response_model=RepeatRequestItem)
def cancel_repeat_request_route(
    request_id: str,
    user: UserContext = Depends(get_current_user),
):
    return cancel_repeat_request(user.user_id, request_id)


@router.get(
    "/admin/repeat-requests",
    response_model=RepeatRequestListResponse,
    dependencies=[Depends(require_role("admin"))],
)
def list_repeat_requests_admin_route(
    status: Optional[RepeatRequestStatus] = Query(None),
):
    return list_repeat_requests_admin(status=status)


@router.post("/admin/repeat-requests/{request_id}/decide", response_model=DecideRepeatRequestResponse)
def decide_repeat_request_route(
    request_id: str,
    payload: DecideRepeatRequestPayload,
    user: UserContext = Depends(require_role("admin")),
):
    return decide_repeat_request(user.user_id, request_id, payload)
