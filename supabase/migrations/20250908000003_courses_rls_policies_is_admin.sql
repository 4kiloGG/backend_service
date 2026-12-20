-- Migration: Update Courses Domain RLS policies to use public.is_admin(auth.uid())
-- Requires existing function:
--   CREATE OR REPLACE FUNCTION public.is_admin(uid uuid)
--   RETURNS boolean AS $$
--     SELECT EXISTS (SELECT 1 FROM students s WHERE s.user_id = uid AND s.role = 'admin');
--   $$ LANGUAGE sql STABLE;
-- If the function name or signature differs, adjust calls below.

-- Safety: enable RLS (no-op if already enabled)
alter table courses enable row level security;
alter table course_enrollments enable row level security;
alter table course_recordings enable row level security;
alter table recording_comments enable row level security;

-- Drop old policies (names from prior migration)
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

-- Re-create policies using is_admin(auth.uid()) instead of JWT claim checks

-- COURSES
drop policy if exists courses_select on courses;
create policy courses_select on courses
for select using (
  is_admin(auth.uid())
  or is_enrolled(id)
  or status = 'active' -- keep catalog visibility rule (remove if undesired)
);

drop policy if exists courses_admin_all on courses;
create policy courses_admin_all on courses
for all using (is_admin(auth.uid())) with check (is_admin(auth.uid()));

-- COURSE ENROLLMENTS
drop policy if exists enrollments_select_own on course_enrollments;
create policy enrollments_select_own on course_enrollments
for select using (
  is_admin(auth.uid()) or student_id = auth.uid()
);

drop policy if exists enrollments_admin_all on course_enrollments;
create policy enrollments_admin_all on course_enrollments
for all using (is_admin(auth.uid())) with check (is_admin(auth.uid()));

-- COURSE RECORDINGS
drop policy if exists recordings_select on course_recordings;
create policy recordings_select on course_recordings
for select using (
  is_admin(auth.uid()) or is_enrolled(course_id)
);

drop policy if exists recordings_admin_all on course_recordings;
create policy recordings_admin_all on course_recordings
for all using (is_admin(auth.uid())) with check (is_admin(auth.uid()));

-- RECORDING COMMENTS
drop policy if exists comments_select on recording_comments;
create policy comments_select on recording_comments
for select using (
  is_admin(auth.uid()) or exists (
    select 1 from course_recordings r
    where r.id = recording_comments.recording_id
      and ( is_admin(auth.uid()) or is_enrolled(r.course_id) )
  )
);

drop policy if exists comments_insert on recording_comments;
create policy comments_insert on recording_comments
for insert with check (
  is_admin(auth.uid()) or exists (
    select 1 from course_recordings r
    where r.id = recording_comments.recording_id
      and is_enrolled(r.course_id)
  )
);

drop policy if exists comments_modify_own on recording_comments;
create policy comments_modify_own on recording_comments
for update using (
  is_admin(auth.uid()) or student_id = auth.uid()
) with check (
  is_admin(auth.uid()) or student_id = auth.uid()
);

drop policy if exists comments_admin_all on recording_comments;
create policy comments_admin_all on recording_comments
for delete using (is_admin(auth.uid()));

-- End migration
