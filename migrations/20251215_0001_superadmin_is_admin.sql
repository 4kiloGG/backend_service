-- Make the RLS helper public.is_admin() accept superadmin as well as admin.
-- Date: 2025-12-15
--
-- security/authz.py ranks superadmin above admin, but the SQL helper used by
-- RLS policies only matched role = 'admin'. Direct (anon key) access from a
-- superadmin was therefore denied at the database layer.
-- Idempotent: create or replace.

create or replace function public.is_admin(uid uuid default auth.uid())
returns boolean
language sql
stable
as $fn$
  select exists (
    select 1 from public.students s
    where s.user_id = uid and s.role in ('admin', 'superadmin')
  );
$fn$;
