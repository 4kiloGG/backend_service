-- Family Leave Requests
-- Date: 2025-09-07
-- Creates table to track member leave requests with multi-party approvals.

CREATE TABLE IF NOT EXISTS public.family_leave_requests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  family_id uuid NOT NULL REFERENCES public.families(id) ON DELETE CASCADE,
  member_id uuid NOT NULL REFERENCES public.family_members(id) ON DELETE CASCADE,
  student_id uuid NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  -- Who initiated the request (student user or admin on behalf)
  requested_by uuid NOT NULL REFERENCES public.students(user_id),
  requested_at timestamptz NOT NULL DEFAULT now(),

  description text,
  father_approved boolean NOT NULL DEFAULT false,
  mother_approved boolean NOT NULL DEFAULT false,
  admin_approved boolean NOT NULL DEFAULT false,

  -- Optional lifecycle timestamps (future use)
  resolved_at timestamptz,
  cancelled_at timestamptz
);

CREATE INDEX IF NOT EXISTS family_leave_requests_family_idx ON public.family_leave_requests (family_id);
CREATE INDEX IF NOT EXISTS family_leave_requests_member_idx ON public.family_leave_requests (member_id);
CREATE INDEX IF NOT EXISTS family_leave_requests_student_idx ON public.family_leave_requests (student_id);
CREATE INDEX IF NOT EXISTS family_leave_requests_requested_at_idx ON public.family_leave_requests (requested_at DESC);

-- Note: Cross-row validation such as ensuring student_id matches member_id.student_id
-- is enforced at the application layer.
