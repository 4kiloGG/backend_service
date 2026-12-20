"""Push notification API endpoints."""

from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional

from security.authz import get_current_user, require_role, UserContext
from services.notifications.channels.push_expo import expo_push_service
from schemas.notification import (
    DevicePlatform,
    DeviceToken,
    DeviceTokenCreate,
    PushNotificationPayload,
    PushNotificationRequest,
)

import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/push", tags=["push_notifications"])


@router.post("/register-device", response_model=dict)
async def register_device_token(
    device_data: DeviceTokenCreate,
    current_user: UserContext = Depends(get_current_user)
):
    """Register a device token for push notifications."""
    
    try:
        result = await expo_push_service.register_device_token(
            user_id=current_user.user_id,
            token=device_data.token,
            platform=device_data.platform,
            device_name=device_data.device_name
        )
        return result
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/unregister-device")
async def unregister_device_token(
    token: str,
    current_user: UserContext = Depends(get_current_user)
):
    """Unregister a device token."""
    
    try:
        result = await expo_push_service.unregister_device_token(token)
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/my-devices")
async def get_my_devices(
    current_user: UserContext = Depends(get_current_user)
):
    """Get current user's registered devices."""
    
    try:
        # Get all active tokens for the user with device info
        from core.supabase.client import get_supabase_client
        supabase = get_supabase_client()
        
        response = (
            supabase.table("device_tokens")
            .select("id,token,platform,device_name,created_at,last_used_at")
            .eq("user_id", current_user.user_id)
            .eq("is_active", True)
            .order("last_used_at", desc=True)
            .execute()
        )
        
        return {"devices": response.data or []}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/test")
async def send_test_notification(
    current_user: UserContext = Depends(require_role("admin"))
):
    """Send a test push notification to current user."""
    
    try:
        result = await expo_push_service.send_test_notification(current_user.user_id)
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Admin endpoints
@router.post("/admin/send")
async def admin_send_push_notification(
    request: PushNotificationRequest,
    current_user: UserContext = Depends(require_role("admin"))
):
    """Send push notification to specific user (admin only)."""
    
    try:
        result = await expo_push_service.send_push_notification(
            user_id=request.user_id,
            title=request.notification.title,
            body=request.notification.body,
            data=request.notification.data,
            action_url=request.notification.click_action,
            platforms=request.platforms
        )
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/admin/broadcast")
async def admin_broadcast_notification(
    notification: PushNotificationPayload,
    target_platforms: Optional[List[DevicePlatform]] = None,
    current_user: UserContext = Depends(require_role("admin"))
):
    """Broadcast push notification to all users (admin only)."""
    
    try:
        from core.supabase.client import get_supabase_client
        supabase = get_supabase_client()
        
        # Only active accounts use the app; pending, rejected and disabled ones get nothing.
        users_response = (
            supabase.table("students")
            .select("user_id")
            .eq("account_verified", "active")
            .execute()
        )
        recipients = [u for u in (users_response.data or []) if u.get("user_id")]

        if not recipients:
            return {"success": True, "message": "No active accounts", "total_users": 0,
                    "success_count": 0, "failure_count": 0, "results": []}
        
        results = []
        success_count = 0
        failure_count = 0
        
        # Send to each user
        for user in recipients:
            result = await expo_push_service.send_push_notification(
                user_id=user["user_id"],
                title=notification.title,
                body=notification.body,
                data=notification.data,
                action_url=notification.click_action,
                platforms=target_platforms
            )
            
            results.append({
                "user_id": user["user_id"],
                "success": result["success"],
                "message": result["message"]
            })
            
            if result["success"]:
                success_count += result.get("success_count", 0)
                failure_count += result.get("failure_count", 0)
        
        return {
            "success": True,
            "message": f"Broadcast completed: {success_count} successful, {failure_count} failed",
            "total_users": len(recipients),
            "success_count": success_count,
            "failure_count": failure_count,
            "results": results
        }
        
    except Exception:
        logger.exception("push broadcast failed")
        raise HTTPException(status_code=500, detail="push_broadcast_failed")


@router.get("/admin/stats")
async def get_push_notification_stats(
    current_user: UserContext = Depends(require_role("admin"))
):
    """Get push notification statistics (admin only)."""
    
    try:
        from core.supabase.client import get_supabase_client
        supabase = get_supabase_client()
        
        # Get device token statistics
        stats_response = (
            supabase.table("device_tokens")
            .select("platform,is_active")
            .execute()
        )
        
        stats = {
            "total_devices": len(stats_response.data) if stats_response.data else 0,
            "active_devices": 0,
            "platform_breakdown": {}
        }
        
        if stats_response.data:
            for device in stats_response.data:
                platform = device["platform"]
                is_active = device["is_active"]
                
                if platform not in stats["platform_breakdown"]:
                    stats["platform_breakdown"][platform] = {"total": 0, "active": 0}
                
                stats["platform_breakdown"][platform]["total"] += 1
                
                if is_active:
                    stats["active_devices"] += 1
                    stats["platform_breakdown"][platform]["active"] += 1
        
        return stats
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))