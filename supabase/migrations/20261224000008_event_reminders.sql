-- Q-d: Configurable scheduled event reminders + idempotent dispatch log.
-- Idempotent migration: safe to run multiple times.

ALTER TABLE public.events
  ADD COLUMN IF NOT EXISTS reminder_offsets_minutes integer[] NOT NULL DEFAULT '{1440}';

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'events_reminder_offsets_count_chk'
  ) THEN
    ALTER TABLE public.events
      ADD CONSTRAINT events_reminder_offsets_count_chk
      CHECK (cardinality(reminder_offsets_minutes) <= 5);
  END IF;
END;
$$;

CREATE TABLE IF NOT EXISTS public.event_reminder_logs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_id uuid NOT NULL REFERENCES public.events(id) ON DELETE CASCADE,
  offset_minutes integer NOT NULL CHECK (offset_minutes > 0),
  scheduled_for timestamptz NOT NULL,
  recipient_count integer NOT NULL DEFAULT 0,
  sent_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (event_id, offset_minutes, scheduled_for)
);

CREATE INDEX IF NOT EXISTS idx_event_reminder_logs_event
  ON public.event_reminder_logs (event_id);

ALTER TABLE public.event_reminder_logs ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'event_reminder_logs'
      AND policyname = 'service_role_all_event_reminder_logs'
  ) THEN
    CREATE POLICY service_role_all_event_reminder_logs
      ON public.event_reminder_logs
      FOR ALL
      TO service_role
      USING (true)
      WITH CHECK (true);
  END IF;
END;
$$;

NOTIFY pgrst, 'reload schema';
