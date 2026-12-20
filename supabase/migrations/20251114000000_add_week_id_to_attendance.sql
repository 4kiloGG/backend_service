-- Guard: only create attendance if missing in this environment.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM information_schema.tables
    WHERE table_schema = 'public'
      AND table_name = 'attendance'
  ) THEN
    CREATE TABLE public.attendance (
      id uuid primary key default gen_random_uuid(),
      student_id uuid not null,
      course_offering_id uuid,
      course_id uuid,
      week_id uuid,
      status text not null default 'present'::text,
      marked_at timestamptz default now()
    );
  END IF;
END $$;

-- Ensure week_id exists even if public.attendance already existed
ALTER TABLE IF EXISTS public.attendance
  ADD COLUMN IF NOT EXISTS week_id uuid;

-- Helpful indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_attendance_offering_week_student
  ON public.attendance (course_offering_id, week_id, student_id);

CREATE INDEX IF NOT EXISTS idx_attendance_course_week_student
  ON public.attendance (course_id, week_id, student_id);
