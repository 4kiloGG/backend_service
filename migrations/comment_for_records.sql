CREATE TABLE IF NOT EXISTS public.recording_comments (
  id uuid not null default gen_random_uuid(),
  recording_id uuid not null,
  student_id uuid not null,
  parent_comment_id uuid,
  body text not null,
  sentiment text not null default 'neutral'::text,
  created_at timestamp with time zone not null default now(),
  constraint recording_comments_pkey primary key (id),
  constraint recording_comments_recording_id_fkey foreign key (recording_id) references public.course_recordings (id) on delete cascade,
  constraint recording_comments_student_id_fkey foreign key (student_id) references public.students (id) on delete cascade,
  constraint recording_comments_parent_id_fkey foreign key (parent_comment_id) references public.recording_comments (id) on delete cascade
);

create index if not exists idx_recording_comments_recording on public.recording_comments using btree (recording_id);

create index if not exists idx_recording_comments_student on public.recording_comments using btree (student_id);