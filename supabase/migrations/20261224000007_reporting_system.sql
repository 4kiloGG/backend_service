-- Q36: Reporting system (templates + immutable archived reports).
-- Idempotent migration: safe to run multiple times.

CREATE TABLE IF NOT EXISTS public.report_templates (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  description text,
  data_source text NOT NULL CHECK (data_source IN ('attendance', 'students', 'courses', 'families', 'events')),
  columns jsonb NOT NULL DEFAULT '[]'::jsonb,
  filters jsonb NOT NULL DEFAULT '{}'::jsonb,
  default_format text NOT NULL DEFAULT 'pdf' CHECK (default_format IN ('pdf', 'csv', 'xlsx')),
  include_stamp_footer boolean NOT NULL DEFAULT false,
  footer_organization text,
  footer_prepared_by text,
  footer_approved_by text,
  schedule_frequency text CHECK (schedule_frequency IS NULL OR schedule_frequency IN ('daily', 'weekly', 'monthly')),
  schedule_enabled boolean NOT NULL DEFAULT false,
  next_run_at timestamptz,
  last_run_at timestamptz,
  created_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_report_templates_schedule
  ON public.report_templates (schedule_enabled, next_run_at)
  WHERE schedule_enabled = true;

CREATE TABLE IF NOT EXISTS public.report_archives (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  template_id uuid REFERENCES public.report_templates(id) ON DELETE SET NULL,
  title text NOT NULL,
  data_source text NOT NULL CHECK (data_source IN ('attendance', 'students', 'courses', 'families', 'events')),
  format text NOT NULL CHECK (format IN ('pdf', 'csv', 'xlsx')),
  columns jsonb NOT NULL DEFAULT '[]'::jsonb,
  filters jsonb NOT NULL DEFAULT '{}'::jsonb,
  include_stamp_footer boolean NOT NULL DEFAULT false,
  footer_organization text,
  footer_prepared_by text,
  footer_approved_by text,
  row_count integer NOT NULL DEFAULT 0,
  filename text NOT NULL,
  content_type text NOT NULL,
  content_base64 text NOT NULL,
  byte_size integer NOT NULL DEFAULT 0,
  sha256 text NOT NULL,
  trigger_source text NOT NULL DEFAULT 'manual' CHECK (trigger_source IN ('manual', 'scheduled')),
  generated_by uuid,
  generated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_report_archives_generated_at
  ON public.report_archives (generated_at DESC);

CREATE INDEX IF NOT EXISTS idx_report_archives_source
  ON public.report_archives (data_source, generated_at DESC);

-- Archived reports are immutable. The only permitted UPDATE is clearing
-- template_id to NULL via the FK ON DELETE SET NULL when a template is deleted.
CREATE OR REPLACE FUNCTION public.prevent_report_archive_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  IF NEW.template_id IS NULL
     AND OLD.template_id IS NOT NULL
     AND (to_jsonb(NEW) - 'template_id') = (to_jsonb(OLD) - 'template_id') THEN
    RETURN NEW;
  END IF;
  RAISE EXCEPTION 'report_archives rows are immutable' USING ERRCODE = '23514';
END;
$$;

DROP TRIGGER IF EXISTS trg_report_archives_immutable ON public.report_archives;
CREATE TRIGGER trg_report_archives_immutable
  BEFORE UPDATE ON public.report_archives
  FOR EACH ROW
  EXECUTE FUNCTION public.prevent_report_archive_mutation();

ALTER TABLE public.report_templates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.report_archives ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'report_templates'
      AND policyname = 'service_role_all_report_templates'
  ) THEN
    CREATE POLICY service_role_all_report_templates
      ON public.report_templates
      FOR ALL
      TO service_role
      USING (true)
      WITH CHECK (true);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'report_archives'
      AND policyname = 'service_role_all_report_archives'
  ) THEN
    CREATE POLICY service_role_all_report_archives
      ON public.report_archives
      FOR ALL
      TO service_role
      USING (true)
      WITH CHECK (true);
  END IF;
END;
$$;

NOTIFY pgrst, 'reload schema';

