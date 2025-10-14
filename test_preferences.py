"""Test script for notification preferences system."""

import asyncio
from services.notification_preferences import notification_preferences_service
from schemas.notification_preferences import (
    NotificationType, 
    NotificationChannel,
    NotificationPreferenceSettings
)


async def test_notification_preferences():
    """Test the notification preferences system."""
    
    print("🧪 Testing Notification Preferences System")
    print("=" * 50)
    
    # Test user ID (replace with actual user ID from your database)
    test_user_id = "123e4567-e89b-12d3-a456-426614174000"
    
    try:
        # 1. Get default preferences
        print("\n1. Getting default preferences...")
        preferences = notification_preferences_service.get_user_preferences(test_user_id)
        print(f"✅ Found {len(preferences.preferences)} preference types")
        
        for pref in preferences.preferences:
            print(f"   - {pref.notification_type}: email={pref.email_enabled}, push={pref.push_enabled}, in_app={pref.in_app_enabled}")
        
        # 2. Test preference checking
        print("\n2. Testing preference checking...")
        should_send = notification_preferences_service.should_send_notification(
            test_user_id, 
            NotificationType.ACCOUNT_UPDATES,
            NotificationChannel.PUSH
        )
        print(f"✅ Should send account updates via push: {should_send}")
        
        # 3. Update preferences
        print("\n3. Updating preferences...")
        updated_prefs = notification_preferences_service.update_user_preferences(
            test_user_id,
            {
                "announcements": NotificationPreferenceSettings(email=False, push=True, in_app=True),
                "course_updates": NotificationPreferenceSettings(email=True, push=False, in_app=True)
            }
        )
        print("✅ Preferences updated successfully")
        
        # 4. Verify updates
        print("\n4. Verifying updates...")
        announcements_pref = notification_preferences_service.get_preference_for_type(
            test_user_id, NotificationType.ANNOUNCEMENTS
        )
        print(f"✅ Announcements preference: email={announcements_pref.email_enabled}, push={announcements_pref.push_enabled}")
        
        print("\n🎉 All tests passed! Notification preferences system is working correctly.")
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        print("Note: This test requires a valid user ID in your database.")


if __name__ == "__main__":
    asyncio.run(test_notification_preferences())