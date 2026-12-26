-- 000_baseline.sql
-- Baseline schema (students) for NEW environments. Do NOT re-run on a database that already has it.

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Language enum, created only if missing
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'language_pref') THEN
        CREATE TYPE public.language_pref AS ENUM ('english','amharic','oromiffa','tigrigna');
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS public.students (
    id uuid DEFAULT uuid_generate_v4() PRIMARY KEY,
    user_id uuid NOT NULL UNIQUE,
    email text NULL,
    phone text NULL,
    academic_year text NULL,
    department text NULL,
    role text NULL DEFAULT 'student',
    gender text NULL,
    profile_image_path text NULL,
    language public.language_pref NULL,
    created_at timestamptz DEFAULT now(),
    updated_at timestamptz DEFAULT now()
);

-- updated_at trigger function: plain CREATE OR REPLACE, no nested $$
CREATE OR REPLACE FUNCTION public.set_timestamp()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trigger_set_timestamp_students') THEN
        CREATE TRIGGER trigger_set_timestamp_students
        BEFORE UPDATE ON public.students
        FOR EACH ROW EXECUTE FUNCTION public.set_timestamp();
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_students_user_id ON public.students(user_id);