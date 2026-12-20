-- Course runs: one edition of a course for one batch (the E.C. year its students joined), taught in
-- one E.C. year. A run with no batch is open to everyone.
-- Registrations (course_enrollments) and offerings belong to a run, so each batch has its own
-- registration QR, students and attendance. See GLOSSARY.md (Course Run) and docs/adr/0002.
-- Idempotent: safe to run more than once.

create table if not exists public.course_runs (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    ec_year integer not null check (ec_year between 1990 and 2200),
    batch_year integer check (batch_year between 1990 and 2200 and batch_year <= ec_year),
    status text not null default 'open' check (status in ('open', 'closed', 'completed')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- One run per course, teaching year and batch (a run with no batch counts as its own batch).
create unique index if not exists idx_course_runs_unique
    on public.course_runs (course_id, ec_year, coalesce(batch_year, 0));
create index if not exists idx_course_runs_course on public.course_runs (course_id);
create index if not exists idx_course_runs_status on public.course_runs (status);

alter table if exists public.course_offerings
    add column if not exists run_id uuid references public.course_runs(id) on delete cascade;
alter table if exists public.course_enrollments
    add column if not exists run_id uuid references public.course_runs(id) on delete cascade;

-- Move existing data into one 2019 E.C. run per course that already has offerings or registrations.
insert into public.course_runs (course_id, ec_year, batch_year, status)
select c.id, 2019, null, 'open'
from public.courses c
where (exists (select 1 from public.course_offerings o where o.course_id = c.id)
    or exists (select 1 from public.course_enrollments e where e.course_id = c.id))
  and not exists (select 1 from public.course_runs r where r.course_id = c.id);

update public.course_offerings o
set run_id = r.id
from public.course_runs r
where o.run_id is null and r.course_id = o.course_id and r.ec_year = 2019 and r.batch_year is null;

update public.course_enrollments e
set run_id = r.id
from public.course_runs r
where e.run_id is null and r.course_id = e.course_id and r.ec_year = 2019 and r.batch_year is null;

-- A student registers once per run, not once per course: the same course can be taken again next year.
alter table if exists public.course_enrollments
    drop constraint if exists course_enrollments_course_id_student_id_key;
create unique index if not exists idx_course_enrollments_run_student
    on public.course_enrollments (run_id, student_id);
create index if not exists idx_course_enrollments_run on public.course_enrollments (run_id);

-- Cohort names are unique within a run, so each batch can reuse "Saturday", "Evening" and so on.
drop index if exists public.idx_course_offerings_course_cohort;
create unique index if not exists idx_course_offerings_run_cohort
    on public.course_offerings (run_id, coalesce(cohort, ''));
create index if not exists idx_course_offerings_run on public.course_offerings (run_id);

-- A student's batch: the E.C. year they joined. Nullable until every profile has one; until then the
-- backend works it out from the year of study in academic_year (utils/ethiopian_calendar.student_batch_year).
alter table if exists public.students
    add column if not exists batch_year integer check (batch_year between 1990 and 2200);
create index if not exists idx_students_batch_year on public.students (batch_year);

alter table public.course_runs enable row level security;

notify pgrst, 'reload schema';
