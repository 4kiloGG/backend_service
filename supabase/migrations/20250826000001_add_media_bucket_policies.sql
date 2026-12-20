-- Migration: Media bucket RLS policies for uploads (announcements & events)
-- Up
-- Enable RLS (should already be enabled by Supabase default) and create policies idempotently.
-- Note: Supabase requires dropping existing policies by name before re-creating; we use IF EXISTS guards.

-- Public read access for media objects (optional tighten later)
DROP POLICY IF EXISTS "Public read media" ON storage.objects;
CREATE POLICY "Public read media" ON storage.objects
  FOR SELECT
  USING (bucket_id = 'media');

-- Allow admins (students.role='admin') to insert into media bucket
DROP POLICY IF EXISTS "Admin insert media" ON storage.objects;
CREATE POLICY "Admin insert media" ON storage.objects
  FOR INSERT
  WITH CHECK (
    bucket_id = 'media' AND (
      auth.role() = 'service_role' OR EXISTS (
        SELECT 1 FROM public.students s WHERE s.user_id = auth.uid() AND s.role = 'admin'
      )
    )
  );

-- Allow admins to update (if ever needed)
DROP POLICY IF EXISTS "Admin update media" ON storage.objects;
CREATE POLICY "Admin update media" ON storage.objects
  FOR UPDATE
  USING (
    bucket_id = 'media' AND (
      auth.role() = 'service_role' OR EXISTS (
        SELECT 1 FROM public.students s WHERE s.user_id = auth.uid() AND s.role = 'admin'
      )
    )
  )
  WITH CHECK (
    bucket_id = 'media'
  );

-- Allow admins to delete
DROP POLICY IF EXISTS "Admin delete media" ON storage.objects;
CREATE POLICY "Admin delete media" ON storage.objects
  FOR DELETE
  USING (
    bucket_id = 'media' AND (
      auth.role() = 'service_role' OR EXISTS (
        SELECT 1 FROM public.students s WHERE s.user_id = auth.uid() AND s.role = 'admin'
      )
    )
  );

-- Down (manual): drop policies if rollback needed
-- DROP POLICY IF EXISTS "Public read media" ON storage.objects;
-- DROP POLICY IF EXISTS "Admin insert media" ON storage.objects;
-- DROP POLICY IF EXISTS "Admin update media" ON storage.objects;
-- DROP POLICY IF EXISTS "Admin delete media" ON storage.objects;
