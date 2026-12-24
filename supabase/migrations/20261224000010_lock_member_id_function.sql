-- next_member_id runs with the owner's rights (SECURITY DEFINER). Postgres lets everyone execute
-- new functions by default, so the public anon key could call it through PostgREST and burn
-- member ID numbers. Only the server (service_role) and the students trigger may use it.
alter function public.next_member_id(integer) set search_path = public;
alter function public.trg_students_member_id() set search_path = public;

revoke all on function public.next_member_id(integer) from public, anon, authenticated;
grant execute on function public.next_member_id(integer) to service_role;

revoke all on function public.trg_students_member_id() from public, anon, authenticated;
