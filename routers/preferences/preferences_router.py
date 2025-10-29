"""Notification preferences API router."""

from fastapi import APIRouter, Depends, HTTPException, status
from typing import Dict
from security.authz import get_current_user, UserContext
from services.notifications.preferences.service import notification_preferences_service
from schemas.notification import (
    NotificationPreferenceSettings,
    NotificationPreferencesResponse,
    NotificationPreferencesUpdate,
    UserNotificationSummary,
)

router = APIRouter(prefix="/notifications/preferences", tags=["Notification Preferences"])


@router.get("/", response_model=NotificationPreferencesResponse)
async def get_notification_preferences(
    current_user: UserContext = Depends(get_current_user)
):
    """
    Get user's notification preferences for all notification types.
    
    Returns the user's current preferences or default preferences if none exist.
    """
    try:
        user_id = current_user["id"]
        preferences = notification_preferences_service.get_user_preferences(user_id)
        return preferences
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve notification preferences: {str(e)}"
        )


@router.put("/", response_model=NotificationPreferencesResponse)
async def update_notification_preferences(
    preferences_update: NotificationPreferencesUpdate,
    current_user: UserContext = Depends(get_current_user)
):
    """
    Update user's notification preferences.
    
    Only provided notification types will be updated. Others remain unchanged.
    """
    try:
        user_id = current_user["id"]
        
        # Convert the update model to the format expected by the service
        preferences_dict = {}
        
        if preferences_update.account_updates is not None:
            preferences_dict["account_updates"] = preferences_update.account_updates
        if preferences_update.announcements is not None:
            preferences_dict["announcements"] = preferences_update.announcements
        if preferences_update.course_updates is not None:
            preferences_dict["course_updates"] = preferences_update.course_updates
        if preferences_update.security_alerts is not None:
            preferences_dict["security_alerts"] = preferences_update.security_alerts
        if preferences_update.blog_updates is not None:
            preferences_dict["blog_updates"] = preferences_update.blog_updates
        if preferences_update.blog_comments is not None:
            preferences_dict["blog_comments"] = preferences_update.blog_comments
        if preferences_update.forum_comments is not None:
            preferences_dict["forum_comments"] = preferences_update.forum_comments
        if preferences_update.event_reminders is not None:
            preferences_dict["event_reminders"] = preferences_update.event_reminders
        
        if not preferences_dict:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No preferences provided for update"
            )
        
        updated_preferences = notification_preferences_service.update_user_preferences(
            user_id, preferences_dict
        )
        
        return updated_preferences
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update notification preferences: {str(e)}"
        )


@router.get("/summary", response_model=UserNotificationSummary)
async def get_preferences_summary(
    current_user: UserContext = Depends(get_current_user)
):
    """
    Get a summary of user's notification preferences.
    
    Returns counts of enabled channels per notification type.
    """
    try:
        user_id = current_user["id"]
        preferences = notification_preferences_service.get_user_preferences(user_id)
        
        enabled_channels = {
            "email": 0,
            "push": 0,
            "in_app": 0
        }
        
        for pref in preferences.preferences:
            if pref.email_enabled:
                enabled_channels["email"] += 1
            if pref.push_enabled:
                enabled_channels["push"] += 1
            if pref.in_app_enabled:
                enabled_channels["in_app"] += 1
        
        return UserNotificationSummary(
            total_types=len(preferences.preferences),
            enabled_channels=enabled_channels,
            last_updated=preferences.updated_at
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get preferences summary: {str(e)}"
        )


@router.post("/reset")
async def reset_to_defaults(
    current_user: UserContext = Depends(get_current_user)
):
    """
    Reset all notification preferences to default values.
    
    This will restore the recommended settings for each notification type.
    """
    try:
        user_id = current_user["id"]
        
        # Create default preferences for all types
        default_updates = {
            "account_updates": NotificationPreferenceSettings(email=True, push=True, in_app=True),
            "announcements": NotificationPreferenceSettings(email=False, push=True, in_app=True),
            "course_updates": NotificationPreferenceSettings(email=True, push=False, in_app=True),
            "security_alerts": NotificationPreferenceSettings(email=True, push=True, in_app=True),
            "blog_comments": NotificationPreferenceSettings(email=False, push=False, in_app=True),
            "event_reminders": NotificationPreferenceSettings(email=True, push=True, in_app=True),
        }
        
        updated_preferences = notification_preferences_service.update_user_preferences(
            user_id, default_updates
        )
        
        return {
            "message": "Notification preferences reset to defaults",
            "preferences": updated_preferences
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reset preferences: {str(e)}"
        )


@router.delete("/")
async def delete_all_preferences(
    current_user: UserContext = Depends(get_current_user)
):
    """
    Delete all notification preferences for the current user.
    
    This is typically used when deleting a user account.
    """
    try:
        user_id = current_user["id"]
        success = notification_preferences_service.delete_user_preferences(user_id)
        
        if success:
            return {"message": "All notification preferences deleted successfully"}
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete notification preferences"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete preferences: {str(e)}"
        )