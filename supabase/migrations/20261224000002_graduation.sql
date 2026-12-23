-- Q27 / Q28: Graduation, program length setting, and read-only graduate status.
-- Idempotent: safe to run more than once.

-- 1. Track when and in which Ethiopian calendar year a student graduated.
ALTER TABLE public.students
  ADD COLUMN IF NOT EXISTS graduated_at timestamptz,
  ADD COLUMN IF NOT EXISTS graduated_ec_year integer;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'students_graduated_ec_year_check'
      AND conrelid = 'public.students'::regclass
  ) THEN
    ALTER TABLE public.students
      ADD CONSTRAINT students_graduated_ec_year_check
      CHECK (graduated_ec_year IS NULL OR (graduated_ec_year >= 1990 AND graduated_ec_year <= 2200));
  END IF;
END $$;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'students_account_verified_check'
      AND conrelid = 'public.students'::regclass
  ) THEN
    ALTER TABLE public.students DROP CONSTRAINT students_account_verified_check;
  END IF;

  ALTER TABLE public.students
    ADD CONSTRAINT students_account_verified_check
    CHECK (account_verified IN ('pending', 'active', 'rejected', 'disabled', 'graduated'));
END $$;

-- 2. Fellowship-wide settings (starting with program_length_years = 5).
CREATE TABLE IF NOT EXISTS public.fellowship_settings (
  key text PRIMARY KEY,
  value jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now(),
  updated_by uuid
);

ALTER TABLE public.fellowship_settings ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS fellowship_settings_service_role_all ON public.fellowship_settings;
CREATE POLICY fellowship_settings_service_role_all
  ON public.fellowship_settings
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

INSERT INTO public.fellowship_settings (key, value)
VALUES ('program_length_years', '5'::jsonb)
ON CONFLICT (key) DO NOTHING;
