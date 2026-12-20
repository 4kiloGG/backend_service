-- Ensure course_enrollments rows have stable primary keys for admin tooling
alter table if exists public.course_enrollments
    add column if not exists id uuid;

update public.course_enrollments
set id = gen_random_uuid()
where id is null;

alter table if exists public.course_enrollments
    alter column id set not null;

-- Add primary key constraint if missing
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = 'public.course_enrollments'::regclass
          AND contype = 'p'
    ) THEN
        ALTER TABLE public.course_enrollments
  DROP CONSTRAINT IF EXISTS course_enrollments_pkey;
        ALTER TABLE public.course_enrollments
  ADD CONSTRAINT course_enrollments_pkey PRIMARY KEY (id);
    END IF;
END $$;

ALTER TABLE IF EXISTS public.course_enrollments
  ALTER COLUMN id SET DEFAULT gen_random_uuid();
