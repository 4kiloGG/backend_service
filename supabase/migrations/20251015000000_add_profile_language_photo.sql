-- Add profile image and language preference to students
-- Date: 2025-10-15

begin;

-- Ensure language enum exists
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'language_pref') THEN
        CREATE TYPE public.language_pref AS ENUM ('english', 'amharic', 'oromiffa', 'tigrigna');
    END IF;
END $$;

-- Extend students profile columns
ALTER TABLE public.students
    ADD COLUMN IF NOT EXISTS profile_image_path text,
    ADD COLUMN IF NOT EXISTS language public.language_pref;

commit;
