-- Q32 / Q29: Semesters, semester-length course runs, auto-completion,
-- Telegram usernames, and per-batch course registration requests.
-- Idempotent: safe to run more than once.

-- 1. Academic semesters per Ethiopian calendar year.
CREATE TABLE IF NOT EXISTS public.semesters (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  ec_year integer NOT NULL CHECK (ec_year BETWEEN 1990 AND 2200),
  semester_number integer NOT NULL CHECK (semester_number IN (1, 2)),
  name text,
  starts_on date NOT NULL,
  ends_on date NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (ends_on > starts_on),
  UNIQUE (ec_year, semester_number)
);

ALTER TABLE public.semesters ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS semesters_service_role_all ON public.semesters;
CREATE POLICY semesters_service_role_all
  ON public.semesters
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

-- 2. Extend course_runs with semester dates, full-year flag, and extension date.
ALTER TABLE public.course_runs
  ADD COLUMN IF NOT EXISTS semester_id uuid REFERENCES public.semesters(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS spans_full_year boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS starts_on date,
  ADD COLUMN IF NOT EXISTS ends_on date,
  ADD COLUMN IF NOT EXISTS extended_until date;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'course_runs_dates_check'
      AND conrelid = 'public.course_runs'::regclass
  ) THEN
    ALTER TABLE public.course_runs DROP CONSTRAINT course_runs_dates_check;
  END IF;
  ALTER TABLE public.course_runs
    ADD CONSTRAINT course_runs_dates_check
    CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on);

  IF EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'course_runs_extended_check'
      AND conrelid = 'public.course_runs'::regclass
  ) THEN
    ALTER TABLE public.course_runs DROP CONSTRAINT course_runs_extended_check;
  END IF;
  ALTER TABLE public.course_runs
    ADD CONSTRAINT course_runs_extended_check
    CHECK (extended_until IS NULL OR ends_on IS NULL OR extended_until >= ends_on);
END $$;

DROP INDEX IF EXISTS public.idx_course_runs_unique;
CREATE UNIQUE INDEX idx_course_runs_unique
  ON public.course_runs (
    course_id,
    ec_year,
    coalesce(batch_year, 0),
    coalesce(semester_id, '00000000-0000-0000-0000-000000000000'::uuid)
  );

-- 3. Telegram handle & optional linked chat id on students.
ALTER TABLE public.students
  ADD COLUMN IF NOT EXISTS telegram_username text,
  ADD COLUMN IF NOT EXISTS telegram_chat_id text;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'students_telegram_username_check'
      AND conrelid = 'public.students'::regclass
  ) THEN
    ALTER TABLE public.students DROP CONSTRAINT students_telegram_username_check;
  END IF;
  ALTER TABLE public.students
    ADD CONSTRAINT students_telegram_username_check
    CHECK (telegram_username IS NULL OR telegram_username ~ '^[A-Za-z][A-Za-z0-9_]{3,31}$');
END $$;

-- 4. Per-run student registration invitations/requests (Q29).
CREATE TABLE IF NOT EXISTS public.course_registration_requests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id uuid NOT NULL REFERENCES public.course_runs(id) ON DELETE CASCADE,
  course_id uuid NOT NULL REFERENCES public.courses(id) ON DELETE CASCADE,
  student_id uuid NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'declined', 'cancelled')),
  invited_by uuid,
  note text,
  channels_sent jsonb NOT NULL DEFAULT '[]'::jsonb,
  responded_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_course_reg_requests_one_pending
  ON public.course_registration_requests (run_id, student_id)
  WHERE status = 'pending';

CREATE INDEX IF NOT EXISTS idx_course_reg_requests_run_status
  ON public.course_registration_requests (run_id, status);

CREATE INDEX IF NOT EXISTS idx_course_reg_requests_student_status
  ON public.course_registration_requests (student_id, status);

ALTER TABLE public.course_registration_requests ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS course_reg_requests_service_role_all ON public.course_registration_requests;
CREATE POLICY course_reg_requests_service_role_all
  ON public.course_registration_requests
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

NOTIFY pgrst, 'reload schema';
