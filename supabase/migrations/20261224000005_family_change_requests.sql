-- Q33: Family change requests (change or request a family with a reason;
-- admin approves and assigns a new family ending old membership immediately,
-- or rejects with a note). No campus field.
-- Idempotent: safe to run more than once.

-- 1. Allow 'change_request' as a family_members.assignment_source.
DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conrelid = 'public.family_members'::regclass
      AND conname = 'family_members_assignment_source_check'
  ) THEN
    ALTER TABLE public.family_members DROP CONSTRAINT family_members_assignment_source_check;
  END IF;

  ALTER TABLE public.family_members
    ADD CONSTRAINT family_members_assignment_source_check
    CHECK (assignment_source IN ('shuffle', 'post_shuffle', 'allocation', 'change_request'));
END $$;

-- 2. Family change requests table.
CREATE TABLE IF NOT EXISTS public.family_change_requests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id uuid NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  current_family_id uuid REFERENCES public.families(id) ON DELETE SET NULL,
  assigned_family_id uuid REFERENCES public.families(id) ON DELETE SET NULL,
  reason text NOT NULL,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'cancelled')),
  decision_note text,
  decided_by uuid,
  decided_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_family_change_requests_one_pending
  ON public.family_change_requests (student_id)
  WHERE status = 'pending';

CREATE INDEX IF NOT EXISTS idx_family_change_requests_status_created
  ON public.family_change_requests (status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_family_change_requests_student_created
  ON public.family_change_requests (student_id, created_at DESC);

ALTER TABLE public.family_change_requests ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS family_change_requests_service_role_all ON public.family_change_requests;
CREATE POLICY family_change_requests_service_role_all
  ON public.family_change_requests
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

NOTIFY pgrst, 'reload schema';
