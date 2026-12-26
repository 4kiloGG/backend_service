-- Q25: Batch on the student, joined date, and batch change history.
-- Idempotent: safe to run more than once.

alter table if exists public.students
    add column if not exists batch_year integer check (batch_year between 1990 and 2200);
alter table if exists public.students
    add column if not exists joined_on date;

create index if not exists idx_students_batch_year on public.students (batch_year);

create table if not exists public.student_batch_history (
    id uuid primary key default gen_random_uuid(),
    student_id uuid not null references public.students(id) on delete cascade,
    from_batch_year integer check (from_batch_year between 1990 and 2200),
    to_batch_year integer not null check (to_batch_year between 1990 and 2200),
    joined_on date,
    reason text not null check (reason in ('backfill', 'initial', 'self_selected', 'repeat', 'admin_correction')),
    changed_by uuid,
    note text,
    created_at timestamptz not null default now()
);

create index if not exists idx_student_batch_history_student
    on public.student_batch_history (student_id, created_at desc);

alter table public.student_batch_history enable row level security;

-- Backfill students.batch_year from legacy academic_year labels (current E.C. year 2019).
-- Leave 'graduate', empty and unrecognised values null so those students pick their batch in the app.
update public.students
set batch_year = case lower(trim(academic_year))
    when 'freshman' then 2019
    when '1' then 2019
    when '1st' then 2019
    when 'y1' then 2019
    when 'sophomore' then 2018
    when '2' then 2018
    when '2nd' then 2018
    when 'y2' then 2018
    when 'junior' then 2017
    when '3' then 2017
    when '3rd' then 2017
    when 'y3' then 2017
    when 'senior' then 2016
    when '4' then 2016
    when '4th' then 2016
    when 'y4' then 2016
    else batch_year
end
where batch_year is null
  and academic_year is not null;

-- Backfill students.joined_on from created_at when absent.
update public.students
set joined_on = created_at::date
where joined_on is null
  and created_at is not null;

-- Record one 'backfill' history entry per student that now has a batch and no history yet.
insert into public.student_batch_history (student_id, from_batch_year, to_batch_year, joined_on, reason, note)
select s.id, null, s.batch_year, s.joined_on, 'backfill', 'Backfilled from legacy academic_year'
from public.students s
where s.batch_year is not null
  and not exists (
      select 1 from public.student_batch_history h where h.student_id = s.id
  );

notify pgrst, 'reload schema';
