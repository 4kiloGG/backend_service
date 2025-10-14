-- 000_baseline.sql
-- Baseline schema snapshot created after initial manual Supabase changes.
-- Apply only to NEW environments. Do NOT re-run on an existing production DB that already has these tables.
-- Adjust data types / constraints to match the actual Supabase dashboard if they differ.

-- =============================
-- EXTENSIONS (ensure commonly used ones)
-- =============================
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- =============================
-- TABLE: students
-- =============================
-- Assumptions:
--   id: primary key (uuid default) OR maybe bigint serial (adjust if needed)
--   user_id: references auth.users (Supabase) - cannot declare FK directly to auth.users in SQL
--   academic_year & department kept TEXT for flexibility; later replace with enums.
--   email duplicated optionally for convenience (nullable).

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

-- Trigger to auto-update updated_at (optional; comment out if using Supabase UI trigger already)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_proc WHERE proname = 'set_timestamp'
    ) THEN
        CREATE OR REPLACE FUNCTION public.set_timestamp()
        RETURNS trigger AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;$$ LANGUAGE plpgsql;
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_trigger WHERE tgname = 'trigger_set_timestamp_students'
    ) THEN
        CREATE TRIGGER trigger_set_timestamp_students
        BEFORE UPDATE ON public.students
        FOR EACH ROW EXECUTE PROCEDURE public.set_timestamp();
    END IF;
END $$;

-- Supporting index for profile lookups
CREATE INDEX IF NOT EXISTS idx_students_user_id ON public.students(user_id);

-- =============================
-- PLACEHOLDER: announcements (future)
-- =============================
-- CREATE TABLE IF NOT EXISTS public.announcements (
--     id uuid DEFAULT uuid_generate_v4() PRIMARY KEY,
--     title text NOT NULL,
--     body text NOT NULL,
--     created_by uuid NULL, -- user_id
--     created_at timestamptz DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_announcements_created_at ON public.announcements(created_at DESC);

-- =============================
-- PLACEHOLDER: kifl_info (future)
-- =============================
-- CREATE TABLE IF NOT EXISTS public.kifl_info (
--     id uuid DEFAULT uuid_generate_v4() PRIMARY KEY,
--     name text NOT NULL,
--     description text NULL,
--     created_at timestamptz DEFAULT now()
-- );

-- =============================
-- POLICIES (examples; adjust to your security model)
-- =============================
-- Enable RLS if desired:
-- ALTER TABLE public.students ENABLE ROW LEVEL SECURITY;
-- Example policy to allow a user to select their own row:
-- CREATE POLICY students_select_own ON public.students
--     FOR SELECT USING (auth.uid() = user_id);
-- Example policy to allow a user to update their own row:
-- CREATE POLICY students_update_own ON public.students
--     FOR UPDATE USING (auth.uid() = user_id);

-- End baseline.
