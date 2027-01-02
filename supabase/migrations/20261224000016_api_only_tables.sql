-- Only the backend reads and writes the tables, with the service role key. Supabase also serves every table
-- at /rest/v1 to anyone holding the project's public key, where only row level security stands in the way,
-- and its rules were looser than the API's: a student could update any column of their own row, role included.
-- Take the tables away from the public roles; the API doesn't use them.
revoke all on all tables in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
-- The same for tables created later.
alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;

-- The one table that never had row level security.
alter table public.family_leave_requests enable row level security;
