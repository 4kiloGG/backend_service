-- Family fixes (ticket 15). Safe to run more than once.

-- A past membership no longer blocks rejoining the same family: only one
-- current membership per student per family.
drop index if exists public.family_members_unique_student_per_family;
create unique index if not exists family_members_unique_current_student_per_family
    on public.family_members (family_id, student_id)
    where left_at is null;

-- Leaders' answers: when each was given (empty means no answer yet, so "no" and
-- "not answered" are no longer the same), and whether the admin approved over a "no".
alter table public.family_leave_requests add column if not exists father_answered_at timestamptz;
alter table public.family_leave_requests add column if not exists mother_answered_at timestamptz;
alter table public.family_leave_requests add column if not exists overrode_leaders boolean not null default false;

comment on column public.family_leave_requests.father_answered_at is 'When the father answered; null means no answer. Answers given before this column existed are not dated.';
comment on column public.family_leave_requests.mother_answered_at is 'When the mother answered; null means no answer. Answers given before this column existed are not dated.';
comment on column public.family_leave_requests.overrode_leaders is 'The admin approved although a leader answered no.';
