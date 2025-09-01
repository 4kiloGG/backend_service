-- Family System Initial Schema
-- Date: 2025-09-01
-- Creates core tables for families, members, apostles, and shuffle runs.

CREATE TABLE IF NOT EXISTS public.family_shuffle_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  executed_by uuid NOT NULL REFERENCES public.students(user_id), -- admin user_id (students.user_id is UNIQUE)
  executed_at timestamptz NOT NULL DEFAULT now(),
  seed text NOT NULL,
  total_families int NOT NULL CHECK (total_families > 0),
  total_students_assigned int NOT NULL CHECK (total_students_assigned >= 0),
  config jsonb NOT NULL DEFAULT '{}'::jsonb,
  notes text
);
CREATE INDEX IF NOT EXISTS family_shuffle_runs_executed_at_idx ON public.family_shuffle_runs (executed_at DESC);

CREATE TABLE IF NOT EXISTS public.apostles (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id uuid REFERENCES public.students(id), -- nullable placeholders allowed
  label text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  shuffle_run_id uuid REFERENCES public.family_shuffle_runs(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS apostles_shuffle_run_idx ON public.apostles (shuffle_run_id);

CREATE TABLE IF NOT EXISTS public.families (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE,
  name text,
  created_at timestamptz NOT NULL DEFAULT now(),
  active boolean NOT NULL DEFAULT true,
  shuffle_run_id uuid REFERENCES public.family_shuffle_runs(id) ON DELETE SET NULL,
  apostle_id uuid REFERENCES public.apostles(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS families_shuffle_run_idx ON public.families (shuffle_run_id);
CREATE INDEX IF NOT EXISTS families_apostle_idx ON public.families (apostle_id);

CREATE TABLE IF NOT EXISTS public.family_members (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  family_id uuid NOT NULL REFERENCES public.families(id) ON DELETE CASCADE,
  student_id uuid NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  role text NOT NULL DEFAULT 'member' CHECK (role IN ('member','father','mother')),
  joined_at timestamptz NOT NULL DEFAULT now(),
  left_at timestamptz,
  assignment_source text NOT NULL DEFAULT 'shuffle' CHECK (assignment_source IN ('shuffle','post_shuffle'))
);
CREATE UNIQUE INDEX IF NOT EXISTS family_members_unique_student_per_family ON public.family_members (family_id, student_id);
CREATE INDEX IF NOT EXISTS family_members_student_idx ON public.family_members (student_id);

-- (Optional future) Enable RLS & add policies. Keeping disabled initially to iterate quickly.
-- ALTER TABLE public.families ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.family_members ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.apostles ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.family_shuffle_runs ENABLE ROW LEVEL SECURITY;

-- Down (manual): drop tables in reverse dependency order if rollback required.