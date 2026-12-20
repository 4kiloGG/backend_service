ALTER TABLE public.students
  ADD COLUMN IF NOT EXISTS account_verified text NOT NULL DEFAULT 'pending';

NOTIFY pgrst, 'reload schema';
