-- A student who left a family (left_at set) can be allocated back into it:
-- only current memberships block the insert, matching the partial unique index.
create or replace function public.commit_family_allocation(
    p_run jsonb,
    p_families jsonb,
    p_apostle_ids uuid[]
) returns jsonb
language plpgsql
security invoker
set search_path = public
as $$
declare
    allocation_run_id uuid;
    family_preview jsonb;
    allocation_family_id uuid;
    apostle_student_id uuid;
    assigned_apostle_id uuid;
    apostle_ids_by_student jsonb := '{}'::jsonb;
    apostle_number integer := 0;
    families_created integer := 0;
    replace_apostles boolean := (p_run->'config'->>'replace_apostles')::boolean;
begin
    insert into public.family_shuffle_runs (
        executed_by, seed, total_families, total_students_assigned, config, notes, run_type
    ) values (
        (p_run->>'executed_by')::uuid, p_run->>'seed',
        (p_run->>'total_families')::integer,
        (p_run->>'total_students_assigned')::integer,
        p_run->'config', null, 'allocation'
    ) returning id into allocation_run_id;

    if replace_apostles then
        foreach apostle_student_id in array p_apostle_ids loop
            apostle_number := apostle_number + 1;
            insert into public.apostles (student_id, label, shuffle_run_id)
            values (apostle_student_id, 'Apostle ' || apostle_number, allocation_run_id)
            returning id into assigned_apostle_id;
            apostle_ids_by_student := apostle_ids_by_student ||
                jsonb_build_object(apostle_student_id::text, assigned_apostle_id);
        end loop;
    end if;

    for family_preview in select value from jsonb_array_elements(p_families) loop
        assigned_apostle_id := (apostle_ids_by_student->>(family_preview->>'apostle_id'))::uuid;
        if (family_preview->>'new_family')::boolean then
            insert into public.families (code, name, shuffle_run_id, apostle_id)
            values (family_preview->>'code', null, allocation_run_id, assigned_apostle_id)
            returning id into allocation_family_id;
            families_created := families_created + 1;
        else
            select f.id into strict allocation_family_id
            from public.families f
            where f.id = (family_preview->>'existing_family_id')::uuid and f.active
            for update;

            if replace_apostles and assigned_apostle_id is not null then
                update public.families f set apostle_id = assigned_apostle_id
                where f.id = allocation_family_id;
            end if;
        end if;

        insert into public.family_members (family_id, student_id, role, assignment_source)
        select allocation_family_id, member.student_id, member.role, 'allocation'
        from (
            select (family_preview->>'mother_id')::uuid as student_id, 'mother' as role
            where (family_preview->>'new_family')::boolean
            union all
            select (family_preview->>'father_id')::uuid, 'father'
            where (family_preview->>'new_family')::boolean
            union all
            select value::uuid, 'member'
            from jsonb_array_elements_text(family_preview->'added_freshmen_ids')
        ) member
        where member.student_id is not null
          and not exists (
              select 1 from public.family_members existing
              where existing.family_id = allocation_family_id
                and existing.student_id = member.student_id
                and existing.left_at is null
          );
    end loop;

    return jsonb_build_object(
        'run_id', allocation_run_id,
        'families_created', families_created,
        'freshmen_assigned', (p_run->>'total_students_assigned')::integer
    );
end;
$$;

-- The API enforces admin access and calls with its service-role client.
-- Do not expose this write operation to direct anonymous or player RPC calls.
revoke all on function public.commit_family_allocation(jsonb, jsonb, uuid[]) from public, anon, authenticated;
grant execute on function public.commit_family_allocation(jsonb, jsonb, uuid[]) to service_role;
