-- Admins change a person's role and disable or enable accounts from the app (Q43).
-- Each change is logged in the same step. Safe to run more than once.
create table if not exists public.account_changes (
    id uuid primary key default gen_random_uuid(),
    student_id uuid not null references public.students(id) on delete cascade,
    changed_by uuid not null,
    from_role text,
    to_role text,
    from_status text not null,
    to_status text not null,
    reason text,
    created_at timestamptz not null default now()
);

create index if not exists account_changes_student_idx on public.account_changes (student_id, created_at desc);
alter table public.account_changes enable row level security;
comment on table public.account_changes is 'Who changed whose role or switched whose account off or on, and when. Written only by change_account.';

-- p_role: the new role, or null. p_status: 'disabled', 'enabled' or null.
-- Returns the log row, or nothing when the account already was that way.
-- students.role and students.account_verified are enums in production and text in a database built from these
-- migrations. So both are read as text, and written through variables that have the column's own type.
create or replace function public.change_account(
    p_student_id uuid, p_actor uuid, p_role text, p_status text, p_reason text, p_at timestamptz
) returns setof public.account_changes
language plpgsql
set search_path = public
as $$
declare
    v_student students%rowtype;
    v_role text;
    v_status text;
    v_new_role students.role%type;
    v_new_status students.account_verified%type;
begin
    -- One change at a time, and only by someone who is an admin right now. As nobody can change their own
    -- account, the admin making the change is always left, even when two admins remove each other at once.
    perform pg_advisory_xact_lock(hashtext('change_account'));
    if not exists (select 1 from students where user_id = p_actor and role = 'admin' and account_verified = 'active') then
        raise exception 'insufficient_role';
    end if;

    select * into v_student from students where id = p_student_id for update;
    if not found then
        raise exception 'student_not_found';
    end if;
    if v_student.user_id = p_actor then
        raise exception 'cannot_change_own_account';
    end if;

    v_role := v_student.role::text;
    v_status := v_student.account_verified::text;
    if p_role is not null then
        if p_role not in ('student', 'qr-moderator', 'course_manager', 'admin') then
            raise exception 'unknown_role';
        end if;
        if v_status <> 'active' then
            raise exception 'role_needs_active_account';
        end if;
        v_role := p_role;
    end if;
    if p_status is not null then
        if p_status not in ('disabled', 'enabled') then
            raise exception 'unknown_status';
        end if;
        if v_status in ('pending', 'rejected') then
            raise exception 'account_not_approved_yet';
        end if;
        if p_status = 'disabled' then
            v_status := 'disabled';
        elsif v_status = 'disabled' then
            v_status := case when v_student.graduated_ec_year is not null then 'graduated' else 'active' end;
        end if;
    end if;

    if v_role is not distinct from v_student.role::text and v_status = v_student.account_verified::text then
        return;
    end if;
    v_new_role := v_role;
    v_new_status := v_status;
    update students set role = v_new_role, account_verified = v_new_status where id = p_student_id;
    return query
    insert into account_changes (student_id, changed_by, from_role, to_role, from_status, to_status, reason, created_at)
    values (p_student_id, p_actor, v_student.role::text, v_role, v_student.account_verified::text, v_status, p_reason, p_at)
    returning *;
end;
$$;

comment on function public.change_account(uuid, uuid, text, text, text, timestamptz) is
    'Changes a person''s role or disables/enables their account and logs it, all or nothing.';

revoke all on function public.change_account(uuid, uuid, text, text, text, timestamptz) from public, anon, authenticated;
grant execute on function public.change_account(uuid, uuid, text, text, text, timestamptz) to service_role;

notify pgrst, 'reload schema';
