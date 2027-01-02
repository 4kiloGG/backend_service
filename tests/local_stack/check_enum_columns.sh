#!/bin/bash
# Production's students.role and students.account_verified are enums; a local database has text there.
# Runs change_account's migration against an enum copy of the table, in its own schema, and rolls everything back.
# Usage, with the local stack running: tests/local_stack/check_enum_columns.sh [migration.sql]
set -euo pipefail
cd "$(dirname "$0")/../.."
migration="${1:-supabase/migrations/20261224000017_account_changes.sql}"
{
cat <<'SQL'
\set ON_ERROR_STOP on
begin;
create schema enumtest;
create type enumtest.student_role as enum ('student', 'qr-moderator', 'course_manager', 'admin');
create type enumtest.account_status as enum ('pending', 'active', 'rejected', 'disabled', 'graduated');
create table enumtest.students (
    id uuid primary key default gen_random_uuid(), user_id uuid not null default gen_random_uuid(), name text,
    role enumtest.student_role, account_verified enumtest.account_status not null, graduated_ec_year int
);
SQL
sed -E 's/public\./enumtest./g; s/search_path = public/search_path = enumtest, public/; /^notify /d' "$migration"
cat <<'SQL'
insert into enumtest.students (name, role, account_verified, graduated_ec_year)
values ('admin', 'admin', 'active', null), ('abel', 'student', 'active', null), ('grad', 'student', 'graduated', 2018);
do $$
declare
    step record;
    got text;
begin
    for step in select * from (values
        (1, 'abel', 'qr-moderator', null, 'student>qr-moderator active>active'),
        (2, 'abel', 'qr-moderator', null, 'no change'),
        (3, 'abel', null, 'disabled', 'qr-moderator>qr-moderator active>disabled'),
        (4, 'abel', null, 'enabled', 'qr-moderator>qr-moderator disabled>active'),
        (5, 'grad', null, 'disabled', 'student>student graduated>disabled'),
        (6, 'grad', null, 'enabled', 'student>student disabled>graduated')
    ) as s(n, who, new_role, new_status, want) order by n loop
        select format('%s>%s %s>%s', c.from_role, c.to_role, c.from_status, c.to_status) into got
        from enumtest.change_account(
            (select id from enumtest.students where name = step.who),
            (select user_id from enumtest.students where name = 'admin'),
            step.new_role, step.new_status, null, now()) c;
        if coalesce(got, 'no change') <> step.want then
            raise exception 'step %: wanted "%", got "%"', step.n, step.want, got;
        end if;
    end loop;
end;
$$;
rollback;
\echo change_account works on enum columns
SQL
} | docker exec -i supabase_db_gibi-gubae-backend psql -U postgres -qAt
