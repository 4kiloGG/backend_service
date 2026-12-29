-- Notifications System Database Schema
-- Date: 2025-10-06

-- Create notifications table for in-app notifications
CREATE TABLE IF NOT EXISTS public.notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    type VARCHAR(50) NOT NULL, -- 'account', 'course', 'announcement', 'security', etc.
    priority VARCHAR(20) DEFAULT 'medium', -- 'high', 'medium', 'low'
    is_read BOOLEAN DEFAULT FALSE,
    is_deleted BOOLEAN DEFAULT FALSE,
    metadata JSONB DEFAULT '{}', -- Flexible data for different notification types
    action_url VARCHAR(500), -- Deep link for mobile/web navigation
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ -- Optional expiration for time-sensitive notifications
);

-- Create device_tokens table for push notifications
CREATE TABLE IF NOT EXISTS public.device_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    token TEXT NOT NULL UNIQUE,
    platform VARCHAR(20) NOT NULL CHECK (platform IN ('ios', 'android', 'web')),
    device_name VARCHAR(100), -- "John's iPhone", "Chrome Browser", etc.
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    last_used_at TIMESTAMPTZ DEFAULT NOW()
);

-- Create notification_preferences table for user customization
CREATE TABLE IF NOT EXISTS public.notification_preferences (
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

-- Indexes optimized for smart polling performance
CREATE INDEX IF NOT EXISTS idx_notifications_user_unread 
ON public.notifications(user_id, is_read, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notifications_user_recent 
ON public.notifications(user_id, created_at DESC) 
WHERE is_deleted = FALSE;

CREATE INDEX IF NOT EXISTS idx_notifications_type_priority 
ON public.notifications(type, priority, created_at DESC);

-- Index for efficient push notification queries
CREATE INDEX IF NOT EXISTS idx_device_tokens_user_active 
ON public.device_tokens(user_id, is_active) 
WHERE is_active = TRUE;

-- Index for notification preferences lookup
CREATE INDEX IF NOT EXISTS idx_notification_preferences_user_type 
ON public.notification_preferences(user_id, notification_type);

-- Enable Row Level Security
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.device_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_preferences ENABLE ROW LEVEL SECURITY;

-- RLS Policies for notifications table
drop policy if exists notifications_select on public.notifications;
CREATE POLICY notifications_select ON public.notifications
FOR SELECT
USING (auth.uid() = user_id);

drop policy if exists notifications_insert on public.notifications;
CREATE POLICY notifications_insert ON public.notifications
FOR INSERT
WITH CHECK (auth.uid() = user_id OR is_admin(auth.uid()));

drop policy if exists notifications_update on public.notifications;
CREATE POLICY notifications_update ON public.notifications
FOR UPDATE
USING (auth.uid() = user_id)
WITH CHECK (auth.uid() = user_id);

drop policy if exists notifications_delete on public.notifications;
CREATE POLICY notifications_delete ON public.notifications
FOR DELETE
USING (auth.uid() = user_id);

-- RLS Policies for device_tokens table
drop policy if exists device_tokens_select on public.device_tokens;
CREATE POLICY device_tokens_select ON public.device_tokens
FOR SELECT
USING (auth.uid() = user_id);

drop policy if exists device_tokens_insert on public.device_tokens;
CREATE POLICY device_tokens_insert ON public.device_tokens
FOR INSERT
WITH CHECK (auth.uid() = user_id);

drop policy if exists device_tokens_update on public.device_tokens;
CREATE POLICY device_tokens_update ON public.device_tokens
FOR UPDATE
USING (auth.uid() = user_id)
WITH CHECK (auth.uid() = user_id);

drop policy if exists device_tokens_delete on public.device_tokens;
CREATE POLICY device_tokens_delete ON public.device_tokens
FOR DELETE
USING (auth.uid() = user_id);

-- RLS Policies for notification_preferences table
drop policy if exists notification_preferences_select on public.notification_preferences;
CREATE POLICY notification_preferences_select ON public.notification_preferences
FOR SELECT
USING (auth.uid() = user_id);

drop policy if exists notification_preferences_insert on public.notification_preferences;
CREATE POLICY notification_preferences_insert ON public.notification_preferences
FOR INSERT
WITH CHECK (auth.uid() = user_id);

drop policy if exists notification_preferences_update on public.notification_preferences;
CREATE POLICY notification_preferences_update ON public.notification_preferences
FOR UPDATE
USING (auth.uid() = user_id)
WITH CHECK (auth.uid() = user_id);

drop policy if exists notification_preferences_delete on public.notification_preferences;
CREATE POLICY notification_preferences_delete ON public.notification_preferences
FOR DELETE
USING (auth.uid() = user_id);

-- Create trigger for updating updated_at timestamp
CREATE OR REPLACE FUNCTION public.update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Apply the trigger to relevant tables
DO $$ 
BEGIN
    -- Only create triggers if they don't exist
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'update_notifications_updated_at') THEN
drop trigger if exists update_notifications_updated_at on public.notifications;
        CREATE TRIGGER update_notifications_updated_at
            BEFORE UPDATE ON public.notifications
            FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();
    END IF;
    
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'update_device_tokens_updated_at') THEN
drop trigger if exists update_device_tokens_updated_at on public.device_tokens;
        CREATE TRIGGER update_device_tokens_updated_at
            BEFORE UPDATE ON public.device_tokens
            FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();
    END IF;
    
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'update_notification_preferences_updated_at') THEN
drop trigger if exists update_notification_preferences_updated_at on public.notification_preferences;
        CREATE TRIGGER update_notification_preferences_updated_at
            BEFORE UPDATE ON public.notification_preferences
            FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();
    END IF;
END $$;

-- Insert default notification preferences for existing users
-- Only insert for users that exist in both students and auth.users tables
INSERT INTO public.notification_preferences (user_id, notification_type, email_enabled, push_enabled, in_app_enabled)
SELECT 
    s.user_id,
    unnest(ARRAY['account_updates', 'announcements', 'course_updates', 'security_alerts']) as notification_type,
    TRUE as email_enabled,
    TRUE as push_enabled,
    TRUE as in_app_enabled
FROM public.students s
INNER JOIN auth.users u ON s.user_id = u.id
WHERE s.user_id IS NOT NULL
ON CONFLICT (user_id, notification_type) DO NOTHING;

-- End of migration