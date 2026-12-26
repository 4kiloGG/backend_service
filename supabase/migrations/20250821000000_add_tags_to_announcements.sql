-- Migration: Add tags column to announcements
-- Up
ALTER TABLE public.announcements
	ADD COLUMN IF NOT EXISTS tags text[] NOT NULL DEFAULT '{}';

-- Optional GIN index for future tag filtering (safe no-op if already exists)
CREATE INDEX IF NOT EXISTS idx_announcements_tags_gin ON public.announcements USING GIN (tags);

-- Down (manual rollback snippet - Postgres cannot easily drop column if in use)
-- ALTER TABLE public.announcements DROP COLUMN IF EXISTS tags;
