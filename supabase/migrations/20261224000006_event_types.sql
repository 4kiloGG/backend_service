-- Q35: Admin-managed event types seeded with 6 defaults.
-- Idempotent: safe to run more than once.

CREATE TABLE IF NOT EXISTS public.event_types (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(?:-[a-z0-9]+)*$'),
  name text NOT NULL UNIQUE,
  description text,
  active boolean NOT NULL DEFAULT true,
  sort_order integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.event_types ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS event_types_service_role_all ON public.event_types;
CREATE POLICY event_types_service_role_all
  ON public.event_types
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

INSERT INTO public.event_types (slug, name, sort_order)
VALUES
  ('fellowship', 'Fellowship', 1),
  ('bible-study', 'Bible Study', 2),
  ('conference', 'Conference', 3),
  ('workshop', 'Workshop', 4),
  ('retreat', 'Retreat', 5),
  ('service', 'Service', 6)
ON CONFLICT (slug) DO NOTHING;

ALTER TABLE public.events
  ADD COLUMN IF NOT EXISTS event_type_id uuid REFERENCES public.event_types(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_events_event_type_id
  ON public.events (event_type_id);

NOTIFY pgrst, 'reload schema';
