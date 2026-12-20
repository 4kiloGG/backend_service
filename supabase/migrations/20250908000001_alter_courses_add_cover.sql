-- Add optional primary cover image column for courses (idempotent)
alter table courses add column if not exists cover_image_url text;