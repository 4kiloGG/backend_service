-- Count course attendance once per student per course run per week (ADR-0001, revision).
-- Safe to run more than once.

alter table public.attendance
    add column if not exists run_id uuid references public.course_runs(id);
alter table public.attendance
    add column if not exists week_number integer;

-- Backfill course records whose offering and week are known. When a student already has
-- several records for one run-week (two offerings, or a double scan), only the earliest
-- gets the run and week; the others stay as history and count towards no week.
with ranked as (
    select a.id,
           o.run_id,
           w.week_number,
           row_number() over (
               partition by a.student_id, o.run_id, w.week_number
               order by a."timestamp", a.id
           ) as rn
    from public.attendance a
    join public.course_offerings o on o.id = a.course_offering_id
    join public.course_weeks w on w.id = a.week_id and w.offering_id = o.id
    where o.run_id is not null
      and a.run_id is null
)
update public.attendance a
set run_id = r.run_id,
    week_number = r.week_number
from ranked r
where a.id = r.id
  and r.rn = 1
  and not exists (
      select 1 from public.attendance x
      where x.student_id = a.student_id
        and x.run_id = r.run_id
        and x.week_number = r.week_number
  );

alter table public.attendance drop constraint if exists attendance_run_week_together;
alter table public.attendance
    add constraint attendance_run_week_together check ((run_id is null) = (week_number is null));

create unique index if not exists attendance_once_per_run_week
    on public.attendance (student_id, run_id, week_number)
    where run_id is not null;

create index if not exists idx_attendance_run_week
    on public.attendance (run_id, week_number);

comment on column public.attendance.run_id is 'Course run this record counts for; null for events and for records from before run-week counting.';
comment on column public.attendance.week_number is 'Week of the run this record counts for; set together with run_id.';
