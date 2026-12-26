-- Q26: Repeat-year requests.
-- Idempotent: safe to run more than once.

create table if not exists public.repeat_year_requests (
    id uuid primary key default gen_random_uuid(),
    student_id uuid not null references public.students(id) on delete cascade,
    from_batch_year integer not null check (from_batch_year between 1990 and 2200),
    to_batch_year integer not null check (to_batch_year between 1990 and 2200 and to_batch_year = from_batch_year + 1),
    reason text,
    status text not null default 'pending' check (status in ('pending', 'approved', 'rejected', 'cancelled')),
    decision_note text,
    decided_by uuid,
    decided_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- At most one pending repeat request per student at a time.
create unique index if not exists idx_repeat_year_requests_one_pending
    on public.repeat_year_requests (student_id)
    where status = 'pending';

create index if not exists idx_repeat_year_requests_status
    on public.repeat_year_requests (status, created_at desc);

create index if not exists idx_repeat_year_requests_student
    on public.repeat_year_requests (student_id, created_at desc);

alter table public.repeat_year_requests enable row level security;

notify pgrst, 'reload schema';
