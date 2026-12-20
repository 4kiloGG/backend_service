"""API router for notifications with smart polling endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Path
from typing import Optional

from security.authz import get_current_user, UserContext, require_role
from services.notifications.service import notification_service
from schemas.notification import (
    BulkNotificationCreate,
    NotificationCreate,
    NotificationListResponse,
    NotificationPollResponse,
    UnreadCountResponse,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("/poll", response_model=NotificationPollResponse)
def poll_notifications(
    user: UserContext = Depends(get_current_user),
    since: Optional[int] = Query(None, description="Timestamp in milliseconds of last check"),
    limit: int = Query(20, ge=1, le=50, description="Maximum number of notifications to return")
):
    """
    Smart polling endpoint for notifications.
    
    This endpoint is optimized for efficient polling and includes:
    - Server hints for optimal polling intervals
    - Unread count for badge display
    - Recent notifications since last check
    """
    return notification_service.get_notifications_poll(
        user_id=user.user_id,
        since=since,
        limit=limit
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
def get_unread_count(user: UserContext = Depends(get_current_user)):
    """Get the count of unread notifications for badge display."""
    return notification_service.get_unread_count(user_id=user.user_id)


@router.get("", response_model=NotificationListResponse)
def get_notifications(
    user: UserContext = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=100, description="Number of notifications per page"),
    cursor: Optional[str] = Query(None, description="Pagination cursor"),
    type: Optional[str] = Query(None, description="Filter by notification type"),
    unread_only: bool = Query(False, description="Show only unread notifications")
):
    """Get paginated list of notifications for history/list view."""
    return notification_service.get_notifications_paginated(
        user_id=user.user_id,
        limit=limit,
        cursor=cursor,
        notification_type=type,
        unread_only=unread_only
    )


@router.put("/{notification_id}/read")
def mark_notification_read(
    notification_id: str = Path(..., description="Notification ID"),
    user: UserContext = Depends(get_current_user)
):
    """Mark a specific notification as read."""
    success = notification_service.mark_as_read(
        user_id=user.user_id,
        notification_id=notification_id
    )
    
    if not success:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    return {"message": "Notification marked as read"}


@router.put("/mark-all-read")
def mark_all_notifications_read(user: UserContext = Depends(get_current_user)):
    """Mark all notifications as read for the current user."""
    count = notification_service.mark_all_as_read(user_id=user.user_id)
    return {"message": f"Marked {count} notifications as read"}


@router.delete("/{notification_id}")
def delete_notification(
    notification_id: str = Path(..., description="Notification ID"),
    user: UserContext = Depends(get_current_user)
):
    """Delete (soft delete) a notification."""
    success = notification_service.delete_notification(
        user_id=user.user_id,
        notification_id=notification_id
    )
    
    if not success:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    return {"message": "Notification deleted"}


# Admin endpoints for bulk operations
@router.post("/bulk", dependencies=[Depends(require_role("admin"))])
def create_bulk_notification(
    bulk_request: BulkNotificationCreate,
    user: UserContext = Depends(get_current_user)
):
    """Create notifications for multiple users (admin only)."""
    count = notification_service.create_bulk_notification(
        bulk_request=bulk_request,
        admin_user_id=user.user_id
    )
    
    return {"message": f"Created {count} notifications"}


@router.post("/cleanup", dependencies=[Depends(require_role("admin"))])
def cleanup_old_notifications(
    days_old: int = Query(30, ge=1, le=365, description="Delete notifications older than this many days"),
    user: UserContext = Depends(get_current_user)
):
    """Clean up old notifications (admin only)."""
    deleted_count = notification_service.cleanup_old_notifications(days_old=days_old)
    return {"message": f"Deleted {deleted_count} old notifications"}


# Test endpoint for development
@router.post("/test", dependencies=[Depends(require_role("admin"))])
def create_test_notification(
    target_user_id: Optional[str] = Query(None, description="Target user ID, defaults to current user"),
    user: UserContext = Depends(get_current_user)
):
    """Create a test notification (admin only, for development)."""
    target_id = target_user_id or user.user_id
    
    notification = notification_service.create_from_template(
        user_id=target_id,
        template_name="system_maintenance",
        template_vars={
            "maintenance_message": "This is a test notification created by an admin."
        }
    )
    
    return {"message": "Test notification created", "notification_id": notification.id}