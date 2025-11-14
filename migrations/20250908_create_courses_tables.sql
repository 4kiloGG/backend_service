-- Courses & Recordings Domain
-- Creates: courses, course_enrollments, course_recordings, recording_comments
-- Assumptions:
--   * students table already exists with primary key id (uuid or text)
--   * No RLS policies defined here (add later via Supabase dashboard or follow-up migration)

create table if not exists courses (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  title text not null,
  description text,
  status text not null default 'active', -- active | archived
  created_at timestamptz not null default now()
);

create table if not exists course_enrollments (
  course_id uuid not null references courses(id) on delete cascade,
  student_id uuid not null references students(id) on delete cascade,
  enrolled_at timestamptz not null default now(),
  completed_at timestamptz,
  unique(course_id, student_id)
);

create index if not exists idx_course_enrollments_student on course_enrollments(student_id);
create index if not exists idx_course_enrollments_course on course_enrollments(course_id);

create table if not exists course_recordings (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses(id) on delete cascade,
  title text not null,
  session_date date,
  audio_url text not null,
  cover_image_url text,
  duration_sec integer,
  created_at timestamptz not null default now()
);

create index if not exists idx_course_recordings_course on course_recordings(course_id);
create index if not exists idx_course_recordings_session_date on course_recordings(session_date);

create table if not exists recording_comments (
  id uuid primary key default gen_random_uuid(),
  recording_id uuid not null references course_recordings(id) on delete cascade,
  student_id uuid not null,
  body text not null,
  sentiment text not null default 'neutral', -- neutral | question | emotion | insight
  created_at timestamptz not null default now()
);

create index if not exists idx_recording_comments_recording on recording_comments(recording_id);
create index if not exists idx_recording_comments_student on recording_comments(student_id);

-- Basic view for listing a user's current (non-completed) enrollments with course summary
create or replace view v_user_courses as
select ce.student_id,
       c.id as course_id,
       c.code,
       c.title,
       c.status,
       ce.completed_at,
       c.created_at
from course_enrollments ce
join courses c on c.id = ce.course_id;

-- NOTE: Add RLS policies separately if required (Supabase environment) to restrict row access.
