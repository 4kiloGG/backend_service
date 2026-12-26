-- Deciding a family leave request in one transaction: record the answers, close the
-- request and, when approved, end the membership. If any step fails, nothing changes,
-- so a request is never closed as approved while the student is still in the family.
-- Safe to run more than once.

create or replace function public.decide_family_leave_request(
    p_request_id uuid,
    p_approved boolean,
    p_father boolean,
    p_mother boolean,
    p_at timestamptz
)
returns setof public.family_leave_requests
language plpgsql
set search_path = public
as $$
declare
    v_request family_leave_requests;
begin
    -- Lock the request so it can't be decided twice, or cancelled meanwhile.
    select * into v_request
    from family_leave_requests
    where id = p_request_id and resolved_at is null and cancelled_at is null
    for update;
    if not found then
        raise exception 'family_leave_request_closed';
    end if;

    -- Answers entered for a leader count as that leader's answer.
    if p_father is not null then
        v_request.father_approved := p_father;
        v_request.father_answered_at := p_at;
    end if;
    if p_mother is not null then
        v_request.mother_approved := p_mother;
        v_request.mother_answered_at := p_at;
    end if;

    if p_approved then
        update family_members
        set left_at = p_at
        where id = v_request.member_id and left_at is null;
    end if;

    return query
    update family_leave_requests
    set father_approved = v_request.father_approved,
        father_answered_at = v_request.father_answered_at,
        mother_approved = v_request.mother_approved,
        mother_answered_at = v_request.mother_answered_at,
        admin_approved = p_approved,
        overrode_leaders = p_approved and (
            (v_request.father_answered_at is not null and not coalesce(v_request.father_approved, false))
            or (v_request.mother_answered_at is not null and not coalesce(v_request.mother_approved, false))
        ),
        resolved_at = p_at
    where id = p_request_id
    returning *;
end;
$$;

comment on function public.decide_family_leave_request(uuid, boolean, boolean, boolean, timestamptz) is
    'Closes a family leave request and, if approved, ends the membership, all or nothing.';

revoke all on function public.decide_family_leave_request(uuid, boolean, boolean, boolean, timestamptz) from public, anon, authenticated;
grant execute on function public.decide_family_leave_request(uuid, boolean, boolean, boolean, timestamptz) to service_role;

notify pgrst, 'reload schema';
