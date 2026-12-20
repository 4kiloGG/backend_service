-- Migration: Ensure media bucket policies (idempotent where possible)
-- NOTE: Supabase UI may already manage these. Review before applying in production.
-- This script creates a public bucket 'media' (no-op if exists) and adds permissive RLS policies
-- restricted to authenticated users with custom JWT claim role = 'admin' for inserts. Adjust claim path as needed.

-- Create bucket via SQL (Supabase requires using storage API normally). Document placeholder.
-- select * from storage.buckets where id = 'media';

-- Enable RLS on storage.objects if not already (Supabase enables by default); policies below assume a custom claim 'role'.

-- Allow anyone (public) to select (read) objects in media bucket (optional if bucket is marked public):
drop policy if exists "Public read media objects" on storage.objects;
create policy "Public read media objects"
  on storage.objects for select
  using ( bucket_id = 'media' );

drop policy if exists "Admin insert media objects" on storage.objects;
create policy "Admin insert media objects"
  on storage.objects for insert
  with check (
    bucket_id = 'media'
    and (auth.jwt() ->> 'role') = 'admin'
  );

drop policy if exists "Admin delete media objects" on storage.objects;
create policy "Admin delete media objects"
  on storage.objects for delete
  using (
    bucket_id = 'media' and (auth.jwt() ->> 'role') = 'admin'
  );

-- NOTE: Depending on Supabase version, you may need to enable the 'immutable' flag on bucket separately via API.
