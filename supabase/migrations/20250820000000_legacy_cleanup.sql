-- Legacy cleanup & indexing migration
-- 1. Drop obsolete 'year' column if it still exists; rename to academic_year already handled in code.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='students' AND column_name='year'
    ) THEN
        ALTER TABLE public.students RENAME COLUMN year TO academic_year_legacy;
    END IF;
END $$;

-- 2. Ensure user_id index (for profile fetch/update performance)
CREATE INDEX IF NOT EXISTS idx_students_user_id ON public.students(user_id);

-- 3. (Optional future) Convert academic_year to enum or constrained values
-- CREATE TYPE academic_year_enum AS ENUM ('freshman','sophomore','junior','senior','graduate');
-- ALTER TABLE public.students ADD COLUMN academic_year_new academic_year_enum;
-- UPDATE public.students SET academic_year_new = academic_year::academic_year_enum WHERE academic_year IS NOT NULL;
-- ALTER TABLE public.students DROP COLUMN academic_year;
-- ALTER TABLE public.students RENAME COLUMN academic_year_new TO academic_year;
