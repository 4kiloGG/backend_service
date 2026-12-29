-- Approving a family change request moves the student in one transaction:
-- end the current membership, join the new family, and mark the request
-- approved. If any step fails, nothing changes, so a student is never left
-- without a family. Safe to run more than once.

create or replace function public.approve_family_change_request(
    p_request_id uuid,
    p_family_id uuid,
    p_admin_id uuid,
    p_note text,
    p_at timestamptz
)
returns setof public.family_change_requests
language plpgsql
set search_path = public
as $$
declare
    v_student_id uuid;
begin
    -- Lock the request so two admins approving at once can't both move the student.
    select student_id into v_student_id
    from family_change_requests
    where id = p_request_id and status = 'pending'
    for update;
    if not found then
        raise exception 'family_change_request_already_decided';
    end if;

    update family_members
    set left_at = p_at
    where student_id = v_student_id and left_at is null;

    insert into family_members (family_id, student_id, role, joined_at, left_at, assignment_source)
    values (p_family_id, v_student_id, 'member', p_at, null, 'change_request');

    return query
    update family_change_requests
    set status = 'approved',
        assigned_family_id = p_family_id,
        decision_note = p_note,
        decided_by = p_admin_id,
        decided_at = p_at,
        updated_at = p_at
    where id = p_request_id
    returning *;
end;
$$;

comment on function public.approve_family_change_request(uuid, uuid, uuid, text, timestamptz) is
    'Moves a student to a new family and approves their change request, all or nothing.';

revoke all on function public.approve_family_change_request(uuid, uuid, uuid, text, timestamptz) from public, anon, authenticated;
grant execute on function public.approve_family_change_request(uuid, uuid, uuid, text, timestamptz) to service_role;

notify pgrst, 'reload schema';
