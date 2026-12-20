"""Admin broadcasting API router."""

from fastapi import APIRouter, Depends, HTTPException, status
from typing import List

from security.authz import get_current_user, require_role, UserContext
from services.notifications.broadcast import broadcast_service
from schemas.notification import (
    BroadcastHistory,
    BroadcastNotificationRequest,
    BroadcastResponse,
    BroadcastStats,
    BroadcastTargetType,
)

router = APIRouter(prefix="/broadcast", tags=["Admin Broadcasting"])


@router.post("/send", response_model=BroadcastResponse)
async def send_broadcast_notification(
    request: BroadcastNotificationRequest,
    current_user: UserContext = Depends(get_current_user),
    _: None = Depends(require_role("admin"))
):
    """
    Send broadcast notification to multiple users.
    
    Allows admins to send custom notifications to:
    - All users
    - Students only
    - Teachers only
    - Admins only  
    - Specific user IDs
    - Active users (last 30 days)
    """
    try:
        admin_user_id = current_user.user_id
        
        # Validate specific user IDs if provided
        if request.target_type == BroadcastTargetType.SPECIFIC_USERS:
            if not request.target_user_ids or len(request.target_user_ids) == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="target_user_ids is required when target_type is 'specific_users'"
                )
        
        # Send the broadcast
        result = broadcast_service.send_broadcast_notification(request, admin_user_id)
        
        if result.status == "failed":
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send broadcast notification: {str(e)}"
        )


@router.get("/history", response_model=List[BroadcastHistory])
async def get_broadcast_history(
    limit: int = 50,
    current_user: UserContext = Depends(get_current_user),
    _: None = Depends(require_role("admin"))
):
    """
    Get broadcast history for the current admin user.
    
    Returns the most recent broadcast notifications sent by this admin.
    """
    try:
        admin_user_id = current_user.user_id
        history = broadcast_service.get_broadcast_history(admin_user_id, limit)
        return history
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get broadcast history: {str(e)}"
        )


@router.get("/stats", response_model=BroadcastStats)
async def get_broadcast_stats(
    current_user: UserContext = Depends(get_current_user),
    _: None = Depends(require_role("admin"))
):
    """
    Get broadcast statistics for the current admin user.
    
    Returns metrics like total broadcasts sent, success rates, channel usage, etc.
    """
    try:
        admin_user_id = current_user.user_id
        stats = broadcast_service.get_broadcast_stats(admin_user_id)
        return stats
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get broadcast stats: {str(e)}"
        )


@router.get("/preview-targets/{target_type}")
async def preview_broadcast_targets(
    target_type: BroadcastTargetType,
    current_user: UserContext = Depends(get_current_user),
    _: None = Depends(require_role("admin"))
):
    """
    Preview how many users would receive a broadcast for a given target type.
    
    Useful for admins to understand the scope before sending.
    """
    try:
        target_user_ids = broadcast_service.get_target_user_ids(target_type)
        
        return {
            "target_type": target_type.value,
            "target_count": len(target_user_ids),
            "preview_user_ids": target_user_ids[:10],  # Show first 10 as preview
            "message": f"Broadcast would reach {len(target_user_ids)} users"
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to preview targets: {str(e)}"
        )


@router.post("/quick-send")
async def quick_broadcast(
    title: str,
    message: str,
    target_type: BroadcastTargetType = BroadcastTargetType.ALL_USERS,
    current_user: UserContext = Depends(get_current_user),
    _: None = Depends(require_role("admin"))
):
    """
    Quick broadcast for simple announcements.
    
    Simplified endpoint for sending basic announcements without all the options.
    """
    try:
        # Create a simple broadcast request
        request = BroadcastNotificationRequest(
            title=title,
            message=message,
            target_type=target_type,
            priority="medium",
            channels={"email": True, "push": True, "in_app": True}
        )
        
        admin_user_id = current_user.user_id
        result = broadcast_service.send_broadcast_notification(request, admin_user_id)
        
        return {
            "message": "Quick broadcast sent successfully",
            "broadcast_id": result.broadcast_id,
            "target_count": result.target_count,
            "status": result.status
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send quick broadcast: {str(e)}"
        )