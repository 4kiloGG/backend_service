create table public.recording_comments (
  id uuid not null default gen_random_uuid (),
  recording_id uuid not null,
  student_id uuid not null,
  parent_comment_id uuid,
  body text not null,
  sentiment text not null default 'neutral'::text,
  created_at timestamp with time zone not null default now(),
  constraint recording_comments_pkey primary key (id),
  constraint recording_comments_recording_id_fkey foreign KEY (recording_id) references course_recordings (id) on delete CASCADE,
  constraint recording_comments_student_id_fkey foreign KEY (student_id) references students (id) on delete CASCADE,
  constraint recording_comments_parent_id_fkey foreign KEY (parent_comment_id) references recording_comments (id) on delete CASCADE
) TABLESPACE pg_default;

create index IF not exists idx_recording_comments_recording on public.recording_comments using btree (recording_id) TABLESPACE pg_default;

create index IF not exists idx_recording_comments_student on public.recording_comments using btree (student_id) TABLESPACE pg_default;