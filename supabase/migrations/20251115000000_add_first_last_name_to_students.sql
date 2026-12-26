-- Add first_name and last_name to students table
-- Date: 2025-11-15

begin;

-- Add first_name and last_name columns to students table
ALTER TABLE public.students
    ADD COLUMN IF NOT EXISTS first_name text,
    ADD COLUMN IF NOT EXISTS last_name text;

commit;

