-- Add broadcast history table for admin broadcasting system
-- Date: 2025-01-07

-- Create broadcast_history table
CREATE TABLE IF NOT EXISTS public.broadcast_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    target_type VARCHAR(50) NOT NULL, -- 'all_users', 'students', 'teachers', etc.
    target_count INTEGER NOT NULL DEFAULT 0,
    sent_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    priority VARCHAR(20) DEFAULT 'medium', -- 'low', 'medium', 'high', 'urgent'
    channels JSONB DEFAULT '{"email": true, "push": true, "in_app": true}',
    action_url VARCHAR(500),
    created_by UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    status VARCHAR(20) DEFAULT 'pending', -- 'pending', 'sending', 'completed', 'failed'
    created_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    scheduled_for TIMESTAMPTZ,
    expires_at TIMESTAMPTZ
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_broadcast_history_created_by 
ON public.broadcast_history(created_by, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_broadcast_history_status 
ON public.broadcast_history(status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_broadcast_history_target_type 
ON public.broadcast_history(target_type, created_at DESC);

-- Enable Row Level Security
ALTER TABLE public.broadcast_history ENABLE ROW LEVEL SECURITY;

-- RLS Policies for broadcast_history table
-- Admins can see their own broadcasts
drop policy if exists broadcast_history_select on public.broadcast_history;
CREATE POLICY broadcast_history_select ON public.broadcast_history
FOR SELECT
USING (
    auth.uid() = created_by 
    OR is_admin(auth.uid())
);

-- Only admins can create broadcast records
drop policy if exists broadcast_history_insert on public.broadcast_history;
CREATE POLICY broadcast_history_insert ON public.broadcast_history
FOR INSERT
WITH CHECK (is_admin(auth.uid()));

-- Only the creator or super admins can update
drop policy if exists broadcast_history_update on public.broadcast_history;
CREATE POLICY broadcast_history_update ON public.broadcast_history
FOR UPDATE
USING (
    auth.uid() = created_by 
    OR is_admin(auth.uid())
)
WITH CHECK (
    auth.uid() = created_by 
    OR is_admin(auth.uid())
);

-- Only super admins can delete broadcast records
drop policy if exists broadcast_history_delete on public.broadcast_history;
CREATE POLICY broadcast_history_delete ON public.broadcast_history
FOR DELETE
USING (is_admin(auth.uid()));

-- Create trigger for updating updated_at timestamp
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'update_broadcast_history_updated_at') THEN
drop trigger if exists update_broadcast_history_updated_at on public.broadcast_history;
        CREATE TRIGGER update_broadcast_history_updated_at
            BEFORE UPDATE ON public.broadcast_history
            FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();
    END IF;
END $$;

INSERT INTO public.broadcast_history (
    title,
    message,
    target_type,
    target_count,
    sent_count,
    failed_count,
    priority,
    channels,
    action_url,
    created_by,
    status,
    created_at,
    completed_at
)
SELECT
    'Welcome to Enhanced Notifications!',
    'The notification system has been upgraded with new features including user preferences and admin broadcasting.',
    'all_users',
    0,
    0,
    0,
    'medium',
    '{"email": true, "push": true, "in_app": true}'::jsonb,
    NULL,
    u.id,
    'completed',
    now(),
    now()
FROM auth.users u
WHERE NOT EXISTS (
    SELECT 1
    FROM public.broadcast_history bh
    WHERE bh.title = 'Welcome to Enhanced Notifications!'
)
LIMIT 1;

-- End of migration
