-- Q31: Permanent Member IDs (`GG-<joining batch>-<number>`).
-- Issued once when a student is active/graduated with a batch year, never changed
-- (repeaters keep their original joining-batch Member ID).
-- Idempotent: safe to run more than once.

-- 1. Column, format constraint, and partial unique index.
ALTER TABLE public.students
  ADD COLUMN IF NOT EXISTS member_id text;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'students_member_id_format_check'
      AND conrelid = 'public.students'::regclass
  ) THEN
    ALTER TABLE public.students DROP CONSTRAINT students_member_id_format_check;
  END IF;

  ALTER TABLE public.students
    ADD CONSTRAINT students_member_id_format_check
    CHECK (member_id IS NULL OR member_id ~ '^GG-[0-9]{4}-[0-9]{4,}$');
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS idx_students_member_id_unique
  ON public.students (member_id)
  WHERE member_id IS NOT NULL;

-- 2. Per-batch sequence counters.
CREATE TABLE IF NOT EXISTS public.member_id_sequences (
  batch_year integer PRIMARY KEY CHECK (batch_year BETWEEN 1990 AND 2200),
  last_seq integer NOT NULL DEFAULT 0 CHECK (last_seq >= 0)
);

ALTER TABLE public.member_id_sequences ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS member_id_sequences_service_role_all ON public.member_id_sequences;
CREATE POLICY member_id_sequences_service_role_all
  ON public.member_id_sequences
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

-- 3. Atomic generator function.
CREATE OR REPLACE FUNCTION public.next_member_id(p_batch_year integer)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_seq integer;
BEGIN
  IF p_batch_year IS NULL OR p_batch_year < 1990 OR p_batch_year > 2200 THEN
    RAISE EXCEPTION 'invalid batch_year for member_id: %', p_batch_year USING ERRCODE = '23514';
  END IF;

  INSERT INTO public.member_id_sequences (batch_year, last_seq)
  VALUES (p_batch_year, 1)
  ON CONFLICT (batch_year)
  DO UPDATE SET last_seq = public.member_id_sequences.last_seq + 1
  RETURNING last_seq INTO v_seq;

  RETURN 'GG-' || p_batch_year::text || '-' || lpad(v_seq::text, 4, '0');
END;
$$;

-- 4. Trigger: auto-issue on active/graduated with batch_year, enforce immutability once issued.
CREATE OR REPLACE FUNCTION public.trg_students_member_id()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND OLD.member_id IS NOT NULL AND NEW.member_id IS DISTINCT FROM OLD.member_id THEN
    RAISE EXCEPTION 'member_id is immutable once issued' USING ERRCODE = '23514';
  END IF;

  IF NEW.member_id IS NULL
     AND NEW.batch_year IS NOT NULL
     AND NEW.account_verified IN ('active', 'graduated') THEN
    NEW.member_id := public.next_member_id(NEW.batch_year);
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_students_member_id ON public.students;
CREATE TRIGGER trg_students_member_id
  BEFORE INSERT OR UPDATE ON public.students
  FOR EACH ROW
  EXECUTE FUNCTION public.trg_students_member_id();

-- 5. Idempotent backfill for existing active/graduated students with a batch year.
DO $$
DECLARE
  r record;
BEGIN
  FOR r IN
    SELECT id, batch_year
    FROM public.students
    WHERE member_id IS NULL
      AND batch_year IS NOT NULL
      AND account_verified IN ('active', 'graduated')
    ORDER BY created_at ASC NULLS LAST, id ASC
  LOOP
    UPDATE public.students
    SET member_id = public.next_member_id(r.batch_year)
    WHERE id = r.id AND member_id IS NULL;
  END LOOP;
END $$;
