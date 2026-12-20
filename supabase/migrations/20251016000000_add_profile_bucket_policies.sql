-- Ensure profile-images bucket storage policies allow user uploads
-- Date: 2025-10-16

begin;

-- Allow anyone to read profile images (bucket is configured public via API)
drop policy if exists "Profile images public read" on storage.objects;
create policy "Profile images public read"
  on storage.objects for select
  using (bucket_id = 'profile-images');

-- Allow authenticated users to insert into their own folder or service role operations
drop policy if exists "Profile images owner insert" on storage.objects;
create policy "Profile images owner insert"
  on storage.objects for insert
  with check (
    bucket_id = 'profile-images'
    and (
      coalesce(auth.jwt() ->> 'role', '') = 'service_role'
      or (
        split_part(name, '/', 1) = 'profiles'
        and auth.uid()::text = split_part(name, '/', 2)
      )
    )
  );

-- Allow updates when request is from same owner (or service role)
drop policy if exists "Profile images owner update" on storage.objects;
create policy "Profile images owner update"
  on storage.objects for update
  using (
    bucket_id = 'profile-images'
    and (
      coalesce(auth.jwt() ->> 'role', '') = 'service_role'
      or (
        split_part(name, '/', 1) = 'profiles'
        and auth.uid()::text = split_part(name, '/', 2)
      )
    )
  )
  with check (
    bucket_id = 'profile-images'
    and (
      coalesce(auth.jwt() ->> 'role', '') = 'service_role'
      or (
        split_part(name, '/', 1) = 'profiles'
        and auth.uid()::text = split_part(name, '/', 2)
      )
    )
  );

-- Allow deletes by same owner or service role
drop policy if exists "Profile images owner delete" on storage.objects;
create policy "Profile images owner delete"
  on storage.objects for delete
  using (
    bucket_id = 'profile-images'
    and (
      coalesce(auth.jwt() ->> 'role', '') = 'service_role'
      or (
        split_part(name, '/', 1) = 'profiles'
        and auth.uid()::text = split_part(name, '/', 2)
      )
    )
  );

commit;
