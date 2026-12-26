-- Course curriculum restructuring: offerings, weeks, chapters, sessions, and resources
-- Generated on 2025-11-06
--
-- This migration introduces a hierarchical curriculum model:
--   courses -> course_offerings -> course_weeks -> course_chapter_sessions -> course_session_blocks/resources
-- Chapters remain course-level structures that can span multiple weeks.
--
-- NOTE: Existing tables such as course_recordings and recording_comments are left intact for
--       migration compatibility. Follow-up migrations can safely drop them once data is moved.

create table if not exists course_offerings (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references courses(id) on delete cascade,
    label text,
    cohort text,
    meeting_day text not null check (meeting_day in ('monday','tuesday','wednesday','thursday','friday','saturday','sunday')),
    meeting_time time without time zone not null,
    timezone text not null,
    attendance_window_minutes integer not null default 30,
    release_offset_minutes integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create unique index if not exists idx_course_offerings_course_cohort on course_offerings(course_id, coalesce(cohort, ''));
create index if not exists idx_course_offerings_course on course_offerings(course_id);

create table if not exists course_weeks (
    id uuid primary key default gen_random_uuid(),
    offering_id uuid not null references course_offerings(id) on delete cascade,
    week_number integer not null check (week_number > 0),
    title text,
    notes text,
    is_published boolean not null default false,
    released_at timestamptz,
    created_at timestamptz not null default now()
);

create unique index if not exists idx_course_weeks_unique_week on course_weeks(offering_id, week_number);
create index if not exists idx_course_weeks_offering on course_weeks(offering_id);

create table if not exists course_chapters (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references courses(id) on delete cascade,
    sequence integer not null check (sequence > 0),
    title text not null,
    description text,
    learning_objectives text[],
    created_at timestamptz not null default now()
);

create unique index if not exists idx_course_chapters_sequence on course_chapters(course_id, sequence);
create index if not exists idx_course_chapters_course on course_chapters(course_id);

create table if not exists course_chapter_sessions (
    id uuid primary key default gen_random_uuid(),
    chapter_id uuid not null references course_chapters(id) on delete cascade,
    week_id uuid not null references course_weeks(id) on delete cascade,
    sequence_in_week integer not null check (sequence_in_week > 0),
    continuation_of uuid references course_chapter_sessions(id) on delete set null,
    session_title text,
    session_overview text,
    is_final_segment boolean not null default false,
    created_at timestamptz not null default now()
);

create index if not exists idx_course_chapter_sessions_week_sequence on course_chapter_sessions(week_id, sequence_in_week);
create index if not exists idx_course_chapter_sessions_chapter on course_chapter_sessions(chapter_id);

create table if not exists course_session_blocks (
    id uuid primary key default gen_random_uuid(),
    session_id uuid not null references course_chapter_sessions(id) on delete cascade,
    block_type text not null check (block_type in ('summary','notes','discussion','assignment','resource_group','announcement','other')),
    heading text,
    content jsonb not null default '{}'::jsonb,
    sequence integer not null default 1,
    created_at timestamptz not null default now()
);

create index if not exists idx_course_session_blocks_session on course_session_blocks(session_id);
create index if not exists idx_course_session_blocks_sequence on course_session_blocks(session_id, sequence);

create table if not exists course_session_resources (
    id uuid primary key default gen_random_uuid(),
    block_id uuid not null references course_session_blocks(id) on delete cascade,
    resource_type text not null check (resource_type in ('pdf','audio','video','image','link','document','other')),
    title text not null,
    description text,
    url text,
    storage_path text,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    constraint course_session_resources_path_check check (coalesce(nullif(url, ''), nullif(storage_path, '')) is not null)
);

create index if not exists idx_course_session_resources_block on course_session_resources(block_id);
create index if not exists idx_course_session_resources_type on course_session_resources(resource_type);
