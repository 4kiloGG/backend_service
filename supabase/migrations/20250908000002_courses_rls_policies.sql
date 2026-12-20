-- RLS Policies for Courses Domain
-- IMPORTANT: Assumes Supabase Auth JWT includes a custom claim 'role' designating 'admin' when applicable.
-- If you use a different claim key, adjust (auth.jwt() ->> 'role').
-- service_role key bypasses all RLS automatically.
-- student identity is assumed to match auth.uid() (string) stored in course_enrollments.student_id.

-- Helper: enrollment check (stable, SECURITY DEFINER to avoid RLS recursion)
create or replace function public.is_enrolled(course uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from course_enrollments ce
    join students s on s.id = ce.student_id
    where ce.course_id = course
      and s.user_id = auth.uid()
  );
$$;

-- Enable RLS
ALTER TABLE courses ENABLE ROW LEVEL SECURITY;
ALTER TABLE course_enrollments ENABLE ROW LEVEL SECURITY;
ALTER TABLE course_recordings ENABLE ROW LEVEL SECURITY;
ALTER TABLE recording_comments ENABLE ROW LEVEL SECURITY;

-- Drop existing policies if re-running (idempotent guards)
drop policy if exists courses_select on courses;
drop policy if exists courses_admin_all on courses;
drop policy if exists enrollments_select_own on course_enrollments;
drop policy if exists enrollments_admin_all on course_enrollments;
drop policy if exists recordings_select on course_recordings;
drop policy if exists recordings_admin_all on course_recordings;
drop policy if exists comments_select on recording_comments;
drop policy if exists comments_insert on recording_comments;
drop policy if exists comments_modify_own on recording_comments;
drop policy if exists comments_admin_all on recording_comments;

-- COURSES
drop policy if exists courses_select on courses;
create policy courses_select on courses
for select using (
  (auth.jwt() ->> 'role') = 'admin'
  or is_enrolled(id)
  or status = 'active' -- (optional) expose active catalog even if not enrolled
);

drop policy if exists courses_admin_all on courses;
create policy courses_admin_all on courses
for all using ((auth.jwt() ->> 'role') = 'admin') with check ((auth.jwt() ->> 'role') = 'admin');

-- COURSE ENROLLMENTS
drop policy if exists enrollments_select_own on course_enrollments;
create policy enrollments_select_own on course_enrollments
for select using (
  (auth.jwt() ->> 'role') = 'admin' or exists (
    select 1 from students s where s.id = course_enrollments.student_id and s.user_id = auth.uid()
  )
);

drop policy if exists enrollments_admin_all on course_enrollments;
create policy enrollments_admin_all on course_enrollments
for all using ((auth.jwt() ->> 'role') = 'admin') with check ((auth.jwt() ->> 'role') = 'admin');

-- COURSE RECORDINGS
drop policy if exists recordings_select on course_recordings;
create policy recordings_select on course_recordings
for select using (
  (auth.jwt() ->> 'role') = 'admin' or is_enrolled(course_id)
);

drop policy if exists recordings_admin_all on course_recordings;
create policy recordings_admin_all on course_recordings
for all using ((auth.jwt() ->> 'role') = 'admin') with check ((auth.jwt() ->> 'role') = 'admin');

-- RECORDING COMMENTS
drop policy if exists comments_select on recording_comments;
create policy comments_select on recording_comments
for select using (
  (auth.jwt() ->> 'role') = 'admin' or exists (
    select 1 from course_recordings r
    where r.id = recording_comments.recording_id
      and ( (auth.jwt() ->> 'role') = 'admin' or is_enrolled(r.course_id) )
  )
);

drop policy if exists comments_insert on recording_comments;
create policy comments_insert on recording_comments
for insert with check (
  (auth.jwt() ->> 'role') = 'admin' or exists (
    select 1 from course_recordings r
    where r.id = recording_comments.recording_id
      and is_enrolled(r.course_id)
  )
);

drop policy if exists comments_modify_own on recording_comments;
create policy comments_modify_own on recording_comments
for update using (
  (auth.jwt() ->> 'role') = 'admin' or exists (
    select 1 from students s where s.id = recording_comments.student_id and s.user_id = auth.uid()
  )
) with check (
  (auth.jwt() ->> 'role') = 'admin' or exists (
    select 1 from students s where s.id = recording_comments.student_id and s.user_id = auth.uid()
  )
);

drop policy if exists comments_admin_all on recording_comments;
create policy comments_admin_all on recording_comments
for delete using ((auth.jwt() ->> 'role') = 'admin');

-- OPTIONAL: tighten open catalog (remove 'status = active' in courses_select if catalog shouldn't be public)

-- STORAGE (MEDIA BUCKET) POLICIES (run in storage schema context)
-- Example: allow public read of course covers & recordings, restrict write to admin.
-- Adjust bucket name if different.
-- NOTE: Execute the below only once in SQL editor (they reference storage.objects)
--
-- create policy "media_course_read" on storage.objects for select
--   using (bucket_id = 'media' and ( position('courses/' in name) = 1 ));
-- create policy "media_course_write_admin" on storage.objects for insert with check (
--   bucket_id = 'media' and (auth.jwt() ->> 'role') = 'admin' and position('courses/' in name) = 1
-- );
-- create policy "media_course_update_admin" on storage.objects for update using (
--   bucket_id = 'media' and (auth.jwt() ->> 'role') = 'admin' and position('courses/' in name) = 1
-- ) with check (
--   bucket_id = 'media' and (auth.jwt() ->> 'role') = 'admin' and position('courses/' in name) = 1
-- );
-- create policy "media_course_delete_admin" on storage.objects for delete using (
--   bucket_id = 'media' and (auth.jwt() ->> 'role') = 'admin' and position('courses/' in name) = 1
-- );

-- END RLS POLICIES MIGRATION