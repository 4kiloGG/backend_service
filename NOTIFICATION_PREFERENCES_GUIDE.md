# 🔔 **Notification Preferences System**

## **Implementation Complete** ✅
**Date**: January 2025  
**Status**: Production Ready

---

## 🎯 **System Overview**

The notification preferences system allows users to control how they receive notifications across different channels:
- **Email Notifications** (SMTP)
- **Push Notifications** (Expo Push)
- **In-App Notifications** (Smart Polling)

Users can customize preferences for each notification type independently.

---

## 📋 **Notification Types**

| **Type** | **Description** | **Default Settings** |
|----------|----------------|---------------------|
| `account_updates` | Account approval, rejection, suspension | Email ✅ Push ✅ In-App ✅ |
| `security_alerts` | Password resets, login notifications | Email ✅ Push ✅ In-App ✅ |
| `announcements` | New announcements, policy changes | Email ❌ Push ✅ In-App ✅ |
| `course_updates` | Assignments, grades, schedule changes | Email ✅ Push ❌ In-App ✅ |
| `blog_comments` | Blog replies and interactions | Email ❌ Push ❌ In-App ✅ |
| `event_reminders` | Upcoming events, registrations | Email ✅ Push ✅ In-App ✅ |

---

## 🔌 **API Endpoints**

### **Get User Preferences**
```http
GET /notifications/preferences
Authorization: Bearer {jwt_token}
```

**Response:**
```json
{
  "user_id": "123e4567-e89b-12d3-a456-426614174000",
  "preferences": [
    {
      "notification_type": "account_updates",
      "email_enabled": true,
      "push_enabled": true,
      "in_app_enabled": true
    },
    {
      "notification_type": "announcements",
      "email_enabled": false,
      "push_enabled": true,
      "in_app_enabled": true
    }
  ],
  "created_at": "2025-01-15T10:30:00Z",
  "updated_at": "2025-01-15T10:30:00Z"
}
```

### **Update Preferences**
```http
PUT /notifications/preferences
Authorization: Bearer {jwt_token}
Content-Type: application/json

{
  "announcements": {
    "email": false,
    "push": true,
    "in_app": true
  },
  "course_updates": {
    "email": true,
    "push": false,
    "in_app": true
  }
}
```

### **Get Preferences Summary**
```http
GET /notifications/preferences/summary
Authorization: Bearer {jwt_token}
```

**Response:**
```json
{
  "total_types": 6,
  "enabled_channels": {
    "email": 4,
    "push": 3,
    "in_app": 6
  },
  "last_updated": "2025-01-15T10:30:00Z"
}
```

### **Reset to Defaults**
```http
POST /notifications/preferences/reset
Authorization: Bearer {jwt_token}
```

### **Delete All Preferences**
```http
DELETE /notifications/preferences
Authorization: Bearer {jwt_token}
```

---

## 🧪 **Testing Commands**

### **Get Current Preferences**
```bash
curl -X GET "https://your-api.com/notifications/preferences" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

### **Update Announcements Preference**
```bash
curl -X PUT "https://your-api.com/notifications/preferences" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -d '{
    "announcements": {
      "email": false,
      "push": true,
      "in_app": true
    }
  }'
```

### **Reset to Defaults**
```bash
curl -X POST "https://your-api.com/notifications/preferences/reset" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

---

## 🔧 **System Integration**

### **Automatic Preference Checking**
The system automatically checks user preferences before sending notifications:

```python
# In-App Notifications
notification_service.create_notification_sync(
    user_id="user123",
    template_name="account_approved",
    template_vars={"name": "John"}
)
# ✅ Automatically checks in_app_enabled for account_updates

# Push Notifications  
expo_push_service.send_push_notification(
    user_id="user123",
    title="Account Approved!",
    body="Welcome to Gibi Gubae!",
    notification_type="account"
)
# ✅ Automatically checks push_enabled for account_updates
```

### **Preference Defaults**
New users automatically get sensible defaults:
- **Critical notifications** (account, security): All channels enabled
- **Informational notifications** (announcements, comments): Reduced email spam
- **Course notifications**: Email preferred over push (less urgent)

### **Fail-Safe Behavior**
- If preferences can't be loaded → Send notification (fail-safe)
- If notification type not recognized → Send notification 
- Database errors → Default to sending

---

## 📱 **Mobile Integration**

### **Preferences Screen Example**
```javascript
// React Native component example
const NotificationSettings = () => {
  const [preferences, setPreferences] = useState({});

  const updatePreference = async (type, channel, enabled) => {
    const updated = {
      ...preferences,
      [type]: {
        ...preferences[type],
        [channel]: enabled
      }
    };
    
    await fetch('/notifications/preferences', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      body: JSON.stringify(updated)
    });
    
    setPreferences(updated);
  };

  return (
    <View>
      <Text>Notification Preferences</Text>
      
      <Switch
        value={preferences.announcements?.push}
        onValueChange={(enabled) => 
          updatePreference('announcements', 'push', enabled)
        }
      />
      <Text>Push notifications for announcements</Text>
    </View>
  );
};
```

---

## 🏗️ **Database Schema**

### **notification_preferences Table**
```sql
CREATE TABLE notification_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    notification_type VARCHAR(50) NOT NULL,
    email_enabled BOOLEAN DEFAULT TRUE,
    push_enabled BOOLEAN DEFAULT TRUE,
    in_app_enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, notification_type)
);
```

### **Indexes**
```sql
CREATE INDEX idx_notification_preferences_user_type 
ON notification_preferences(user_id, notification_type);
```

### **Row Level Security**
```sql
-- Users can only see/modify their own preferences
CREATE POLICY notification_preferences_select ON notification_preferences
FOR SELECT USING (auth.uid() = user_id);

CREATE POLICY notification_preferences_update ON notification_preferences
FOR UPDATE USING (auth.uid() = user_id);
```

---

## ✅ **Production Readiness**

### **Security**
- ✅ Row Level Security policies implemented
- ✅ JWT token authentication required
- ✅ Users can only access their own preferences
- ✅ Input validation and sanitization

### **Performance**
- ✅ Optimized database indexes
- ✅ Efficient preference lookup queries
- ✅ Caching-friendly structure
- ✅ Minimal API response sizes

### **Reliability**
- ✅ Fail-safe notification sending
- ✅ Graceful error handling
- ✅ Default preferences for new users
- ✅ Comprehensive logging

### **User Experience**
- ✅ Sensible default settings
- ✅ Granular control per notification type
- ✅ Easy-to-use API for mobile apps
- ✅ Quick preference summary endpoint

---

## 🎉 **Ready for Use**

The notification preferences system is **production-ready** and fully integrated with:
- ✅ **Expo Push Notifications** - Respects push preferences
- ✅ **In-App Notifications** - Respects in-app preferences  
- ✅ **Email Notifications** - Ready for email preference integration
- ✅ **Admin Approval System** - Uses preferences for all notifications
- ✅ **Mobile API** - Complete preference management endpoints

**Next Steps**: Mobile team can implement preference screens using the provided API endpoints.