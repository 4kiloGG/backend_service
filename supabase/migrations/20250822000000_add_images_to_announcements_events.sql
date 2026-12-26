-- Migration: Add image columns to announcements and events (nullable, future backfill)
-- Up
ALTER TABLE public.announcements
	ADD COLUMN IF NOT EXISTS image_path text,
	ADD COLUMN IF NOT EXISTS image_alt text;

ALTER TABLE public.events
	ADD COLUMN IF NOT EXISTS image_path text,
	ADD COLUMN IF NOT EXISTS image_alt text;

-- Optional: store dominant color for placeholder usage in future
-- ALTER TABLE public.announcements ADD COLUMN IF NOT EXISTS image_dominant_color char(7);
-- ALTER TABLE public.events ADD COLUMN IF NOT EXISTS image_dominant_color char(7);

-- Down (manual)
-- ALTER TABLE public.announcements DROP COLUMN IF EXISTS image_path;
-- ALTER TABLE public.announcements DROP COLUMN IF EXISTS image_alt;
-- ALTER TABLE public.events DROP COLUMN IF EXISTS image_path;
-- ALTER TABLE public.events DROP COLUMN IF EXISTS image_alt;
