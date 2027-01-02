"""Admin router for user management endpoints."""

from fastapi import APIRouter, Body, HTTPException, Depends
from services.admin.admin_approve import AdminApprove
from services.admin.accounts import change_account, get_account
from services.admin.stats import get_admin_stats
from services.batch import list_batch_history, update_student_batch
from schemas.admin_account import AccountReason, AccountResponse, AccountRoleUpdate
from schemas.admin_stats import AdminStatsResponse
from schemas.registration.student import AdminStudentCreateRequest, AdminStudentCreateResponse
from services.registration.registration_service import RegistrationService
from schemas.batch import (
    AdminApproveUserRequest,
    AdminUpdateBatchRequest,
    BatchHistoryListResponse,
    StudentBatchResponse,
)
from security.authz import require_role
from typing import List, Dict, Any, Optional

# Import broadcast router
from routers.admin.broadcast.broadcast_router import router as broadcast_router

router = APIRouter(prefix="/admin", tags=["Admin"])

# Include broadcast router
router.include_router(broadcast_router)
service = AdminApprove()

@router.get(
    "/stats",
    response_model=AdminStatsResponse,
    dependencies=[Depends(require_role("admin"))],
)
def admin_stats():
    """Dashboard figures: approvals pending, draft posts, events in the next 7 days, active students, family leave requests waiting."""
    return get_admin_stats()


@router.post(
    "/students",
    response_model=AdminStudentCreateResponse,
    status_code=201,
    dependencies=[Depends(require_role("admin"))],
)
def admin_create_student(payload: AdminStudentCreateRequest):
    """Add a student with any email (self-registration requires an AAU student email). The account is active at once."""
    try:
        return RegistrationService().admin_create_student(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/users/pending", response_model=List[Dict[str, Any]])
def get_pending_users(user: dict = Depends(require_role("admin"))):
    """Get list of users pending approval."""
    try:
        return service.get_pending_users()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/users/{user_id}/approve")
def approve_user(
    user_id: str,
    payload: Optional[AdminApproveUserRequest] = Body(None),
    user: object = Depends(require_role("admin")),
):
    """Approve a pending user account, optionally confirming batch year and joined date."""
    try:
        admin_id = user.user_id
        if payload is None or (payload.batch_year is None and payload.joined_on is None):
            return service.approve_user(user_id, admin_id)
        return service.approve_user(
            user_id,
            admin_id,
            batch_year=payload.batch_year,
            joined_on=payload.joined_on,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.patch(
    "/students/{student_id}/batch",
    response_model=StudentBatchResponse,
)
def update_student_batch_route(
    student_id: str,
    payload: AdminUpdateBatchRequest,
    user: object = Depends(require_role("admin")),
):
    """Correct a student's batch year (and optionally joined date) and record history."""
    return update_student_batch(student_id, payload, admin_user_id=user.user_id)


@router.get(
    "/students/{student_id}/batch-history",
    response_model=BatchHistoryListResponse,
    dependencies=[Depends(require_role("admin"))],
)
def get_student_batch_history_route(student_id: str):
    """List a student's batch history, newest first."""
    return list_batch_history(student_id)


@router.get("/students/{student_id}/account", response_model=AccountResponse)
def get_account_route(student_id: str, user: object = Depends(require_role("admin"))):
    """A person's role, account status and the log of changes to them."""
    return get_account(student_id, user.user_id)


@router.patch("/students/{student_id}/role", response_model=AccountResponse)
def change_role_route(student_id: str, payload: AccountRoleUpdate, user: object = Depends(require_role("admin"))):
    """Give an active person another role. Nobody can change their own."""
    return change_account(student_id, user.user_id, role=payload.role, reason=payload.reason)


@router.post("/students/{student_id}/disable", response_model=AccountResponse)
def disable_account_route(
    student_id: str, payload: Optional[AccountReason] = Body(None), user: object = Depends(require_role("admin"))
):
    """Switch an account off: the person can only see their own profile until it is enabled again."""
    return change_account(student_id, user.user_id, status="disabled", reason=payload.reason if payload else None)


@router.post("/students/{student_id}/enable", response_model=AccountResponse)
def enable_account_route(
    student_id: str, payload: Optional[AccountReason] = Body(None), user: object = Depends(require_role("admin"))
):
    """Switch a disabled account on again, with the role it had. A graduate is a graduate again."""
    return change_account(student_id, user.user_id, status="enabled", reason=payload.reason if payload else None)

@router.post("/users/{user_id}/reject")
def reject_user(
    user_id: str,
    reason: Optional[str] = None,
    payload: Optional[AccountReason] = Body(None),
    user: object = Depends(require_role("admin")),
):
    """Reject a pending user account. The reason (in the body, as the app sends it, or in the query) is sent to them."""
    try:
        admin_id = user.user_id
        return service.reject_user(user_id, admin_id, (payload.reason if payload else None) or reason)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))