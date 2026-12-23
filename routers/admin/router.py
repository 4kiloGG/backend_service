"""Admin router for user management endpoints."""

from fastapi import APIRouter, HTTPException, Depends
from services.admin.admin_approve import AdminApprove
from services.admin.stats import get_admin_stats
from schemas.admin_stats import AdminStatsResponse
from security.authz import require_role
from typing import List, Dict, Any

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


@router.get("/users/pending", response_model=List[Dict[str, Any]])
def get_pending_users(user: dict = Depends(require_role("admin"))):
    """Get list of users pending approval."""
    try:
        return service.get_pending_users()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/users/{user_id}/approve")
def approve_user(user_id: str, user: object = Depends(require_role("admin"))):
    """Approve a pending user account."""
    try:
        admin_id = user.user_id
        return service.approve_user(user_id, admin_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/users/{user_id}/reject")
def reject_user(user_id: str, reason: str = None, user: object = Depends(require_role("admin"))):
    """Reject a pending user account."""
    try:
        admin_id = user.user_id
        return service.reject_user(user_id, admin_id, reason)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))