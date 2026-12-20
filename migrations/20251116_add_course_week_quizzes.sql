-- Weekly quiz tables for course curriculum weeks
-- Generated on 2025-11-16

create table if not exists course_week_quizzes (
    id uuid primary key default gen_random_uuid(),
    week_id uuid not null references course_weeks(id) on delete cascade,
    title text not null,
    description text,
    passing_score integer not null default 0 check (passing_score >= 0),
    time_limit_minutes integer check (time_limit_minutes is null or time_limit_minutes > 0),
    max_attempts integer not null default 1 check (max_attempts > 0),
    published boolean not null default false,
    created_by uuid,
    updated_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create unique index if not exists idx_course_week_quizzes_week on course_week_quizzes(week_id);
create index if not exists idx_course_week_quizzes_week_published on course_week_quizzes(week_id, published);

create table if not exists course_week_quiz_questions (
    id uuid primary key default gen_random_uuid(),
    quiz_id uuid not null references course_week_quizzes(id) on delete cascade,
    question_type text not null check (question_type in ('multiple_choice','multi_select','true_false','short_answer')),
    prompt text not null,
    options jsonb not null default '[]'::jsonb,
    answer_key jsonb not null,
    points integer not null default 1 check (points >= 0),
    sequence integer not null default 1,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_course_week_quiz_questions_quiz on course_week_quiz_questions(quiz_id);
create index if not exists idx_course_week_quiz_questions_sequence on course_week_quiz_questions(quiz_id, sequence);

create table if not exists course_week_quiz_attempts (
    id uuid primary key default gen_random_uuid(),
    quiz_id uuid not null references course_week_quizzes(id) on delete cascade,
    student_id uuid not null references students(id) on delete cascade,
    attempt_number integer not null default 1 check (attempt_number > 0),
    status text not null default 'in_progress' check (status in ('in_progress','submitted','passed','failed')),
    score integer not null default 0 check (score >= 0),
    max_score integer not null default 0 check (max_score >= 0),
    responses jsonb not null default '[]'::jsonb,
    feedback jsonb,
    started_at timestamptz not null default now(),
    submitted_at timestamptz,
    constraint uq_quiz_attempt_student_number unique (quiz_id, student_id, attempt_number)
);

create index if not exists idx_course_week_quiz_attempts_quiz on course_week_quiz_attempts(quiz_id);
create index if not exists idx_course_week_quiz_attempts_student on course_week_quiz_attempts(student_id);
create index if not exists idx_course_week_quiz_attempts_status on course_week_quiz_attempts(quiz_id, student_id, status);

-- Helper to determine if the caller can see a published quiz (enrolled + week released)
create or replace function public.user_can_view_quiz(quiz uuid, uid uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
    select exists (
        select 1
        from course_week_quizzes q
        join course_weeks cw on cw.id = q.week_id
        join course_offerings co on co.id = cw.offering_id
        join course_enrollments ce on ce.course_id = co.course_id
        join students s on s.id = ce.student_id
        where q.id = quiz
            and q.published
            and cw.is_published
            and (cw.released_at is null or cw.released_at <= timezone('utc', now()))
            and s.user_id = uid
    );
$$;

alter table if exists course_week_quizzes enable row level security;
alter table if exists course_week_quiz_questions enable row level security;
alter table if exists course_week_quiz_attempts enable row level security;

drop policy if exists course_week_quizzes_select on course_week_quizzes;
drop policy if exists course_week_quizzes_admin_all on course_week_quizzes;
drop policy if exists course_week_quiz_questions_admin_all on course_week_quiz_questions;
drop policy if exists course_week_quiz_attempts_select on course_week_quiz_attempts;
drop policy if exists course_week_quiz_attempts_insert on course_week_quiz_attempts;
drop policy if exists course_week_quiz_attempts_update on course_week_quiz_attempts;
drop policy if exists course_week_quiz_attempts_admin_all on course_week_quiz_attempts;

drop policy if exists course_week_quizzes_select on course_week_quizzes;
create policy course_week_quizzes_select on course_week_quizzes
for select using (
    public.has_course_admin_role() or public.user_can_view_quiz(id, auth.uid())
);

drop policy if exists course_week_quizzes_admin_all on course_week_quizzes;
create policy course_week_quizzes_admin_all on course_week_quizzes
for all using (public.has_course_admin_role()) with check (public.has_course_admin_role());

drop policy if exists course_week_quiz_questions_admin_all on course_week_quiz_questions;
create policy course_week_quiz_questions_admin_all on course_week_quiz_questions
for all using (public.has_course_admin_role()) with check (public.has_course_admin_role());

drop policy if exists course_week_quiz_attempts_select on course_week_quiz_attempts;
create policy course_week_quiz_attempts_select on course_week_quiz_attempts
for select using (
    public.has_course_admin_role() or exists (
        select 1 from students s where s.id = course_week_quiz_attempts.student_id and s.user_id = auth.uid()
    )
);

drop policy if exists course_week_quiz_attempts_insert on course_week_quiz_attempts;
create policy course_week_quiz_attempts_insert on course_week_quiz_attempts
for insert with check (
    public.has_course_admin_role() or (
        exists (
            select 1 from students s where s.id = course_week_quiz_attempts.student_id and s.user_id = auth.uid()
        )
        and public.user_can_view_quiz(course_week_quiz_attempts.quiz_id, auth.uid())
    )
);

drop policy if exists course_week_quiz_attempts_update on course_week_quiz_attempts;
create policy course_week_quiz_attempts_update on course_week_quiz_attempts
for update using (
    public.has_course_admin_role() or exists (
        select 1 from students s where s.id = course_week_quiz_attempts.student_id and s.user_id = auth.uid()
    )
)
with check (
    public.has_course_admin_role() or (
        exists (
            select 1 from students s where s.id = course_week_quiz_attempts.student_id and s.user_id = auth.uid()
        )
        and public.user_can_view_quiz(course_week_quiz_attempts.quiz_id, auth.uid())
    )
);

drop policy if exists course_week_quiz_attempts_admin_all on course_week_quiz_attempts;
create policy course_week_quiz_attempts_admin_all on course_week_quiz_attempts
for all using (public.has_course_admin_role()) with check (public.has_course_admin_role());
