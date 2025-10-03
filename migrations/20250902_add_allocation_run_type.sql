-- Allocation Phase 3 Migration
-- Date: 2025-09-02
-- Adds run_type to family_shuffle_runs (enum-like constraint) and extends assignment_source values.

ALTER TABLE public.family_shuffle_runs
  ADD COLUMN IF NOT EXISTS run_type text NOT NULL DEFAULT 'shuffle';

-- Constrain run_type to allowed values (shuffle, allocation). Use a CHECK; replace if already exists.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'family_shuffle_runs_run_type_check'
  ) THEN
    ALTER TABLE public.family_shuffle_runs
      ADD CONSTRAINT family_shuffle_runs_run_type_check CHECK (run_type IN ('shuffle','allocation'));
  END IF;
END$$;

-- Extend assignment_source enum for family_members to include 'allocation'. Need to drop & recreate constraint.
DO $$
DECLARE
  constr TEXT;
BEGIN
  SELECT conname INTO constr FROM pg_constraint
    WHERE conrelid = 'public.family_members'::regclass AND conname = 'family_members_assignment_source_check';
  IF constr IS NOT NULL THEN
    ALTER TABLE public.family_members DROP CONSTRAINT family_members_assignment_source_check;
  END IF;
  ALTER TABLE public.family_members ADD CONSTRAINT family_members_assignment_source_check
    CHECK (assignment_source IN ('shuffle','post_shuffle','allocation'));
END$$;

-- Index for querying allocation runs quickly (optional)
CREATE INDEX IF NOT EXISTS family_shuffle_runs_run_type_idx ON public.family_shuffle_runs (run_type, executed_at DESC);

-- Down (manual): drop index, drop constraint, remove column if needed.