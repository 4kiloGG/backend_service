begin;

-- Helper: ensure admin lookup uses canonical students.role state
create or replace function public.is_admin(uid uuid)
returns boolean language sql stable as $$
  select exists (
    select 1 from students s where s.user_id = uid and s.role = 'admin'
  );
$$;

-- Helper: generic role check for custom roles (qr-moderator etc.)
create or replace function public.has_role(role_name text)
returns boolean language sql stable as $$
  select exists (
    select 1 from students s where s.user_id = auth.uid() and s.role = role_name
  );
$$;

-- Helper: map auth.uid() to the caller's student row
create or replace function public.is_self(student_uuid uuid)
returns boolean language sql stable as $$
  select exists (
    select 1 from students s where s.id = student_uuid and s.user_id = auth.uid()
  );
$$;

-- Helper: enrollment predicate keyed by auth.uid()
create or replace function public.is_enrolled(course uuid)
returns boolean language sql stable as $$
  select exists (
    select 1
    from course_enrollments ce
    join students s on s.id = ce.student_id
    where ce.course_id = course
      and s.user_id = auth.uid()
  );
$$;

-- STUDENTS --------------------------------------------------------------
alter table if exists students enable row level security;

drop policy if exists students_select_self on students;
drop policy if exists students_update_self on students;
drop policy if exists students_admin_all on students;

create policy students_select_self on students
  for select
  using (
    is_admin(auth.uid())
    or user_id = auth.uid()
  );

create policy students_update_self on students
  for update
  using (
    is_admin(auth.uid())
    or user_id = auth.uid()
  )
  with check (
    is_admin(auth.uid())
    or user_id = auth.uid()
  );

create policy students_admin_all on students
  for all
  using (is_admin(auth.uid()))
  with check (is_admin(auth.uid()));

-- NOTIFICATIONS ---------------------------------------------------------
alter table if exists notifications enable row level security;

drop policy if exists notifications_select on notifications;
drop policy if exists notifications_insert on notifications;
drop policy if exists notifications_update on notifications;
drop policy if exists notifications_delete on notifications;
drop policy if exists notifications_select_own on notifications;
drop policy if exists notifications_update_own on notifications;
drop policy if exists notifications_delete_own on notifications;
drop policy if exists notifications_admin_all on notifications;

create policy notifications_select_self on notifications
  for select
  using (
    user_id = auth.uid()
    or is_admin(auth.uid())
  );

create policy notifications_update_self on notifications
  for update
  using (
    user_id = auth.uid()
    or is_admin(auth.uid())
  )
  with check (
    user_id = auth.uid()
    or is_admin(auth.uid())
  );

create policy notifications_delete_self on notifications
  for delete
  using (
    user_id = auth.uid()
    or is_admin(auth.uid())
  );

create policy notifications_insert_admin on notifications
  for insert
  with check (is_admin(auth.uid()));

-- RECORDING COMMENTS ---------------------------------------------------
alter table if exists recording_comments enable row level security;

drop policy if exists comments_select on recording_comments;
drop policy if exists comments_insert on recording_comments;
drop policy if exists comments_modify_own on recording_comments;
drop policy if exists comments_admin_all on recording_comments;

create policy recording_comments_select_access on recording_comments
  for select
  using (
    is_admin(auth.uid())
    or exists (
      select 1
      from course_recordings r
      where r.id = recording_comments.recording_id
        and is_enrolled(r.course_id)
    )
  );

create policy recording_comments_insert_access on recording_comments
  for insert
  with check (
    is_admin(auth.uid())
    or exists (
      select 1
      from course_recordings r
      where r.id = recording_comments.recording_id
        and is_enrolled(r.course_id)
    )
  );

create policy recording_comments_update_own on recording_comments
  for update
  using (
    is_admin(auth.uid())
    or is_self(student_id)
  )
  with check (
    is_admin(auth.uid())
    or is_self(student_id)
  );

create policy recording_comments_delete_admin on recording_comments
  for delete
  using (is_admin(auth.uid()));

-- EVENTS ----------------------------------------------------------------
alter table if exists events enable row level security;

drop policy if exists events_select_public on events;
drop policy if exists events_admin_all on events;

create policy events_select_all on events
  for select
  using (true);

create policy events_admin_all on events
  for all
  using (is_admin(auth.uid()))
  with check (is_admin(auth.uid()));

-- COURSES ---------------------------------------------------------------
alter table if exists courses enable row level security;
alter table if exists course_enrollments enable row level security;
alter table if exists course_recordings enable row level security;

drop policy if exists courses_select on courses;
drop policy if exists courses_admin_all on courses;
drop policy if exists enrollments_select_own on course_enrollments;
drop policy if exists enrollments_admin_all on course_enrollments;
drop policy if exists recordings_select on course_recordings;
drop policy if exists recordings_admin_all on course_recordings;

create policy courses_select_access on courses
  for select
  using (
    is_admin(auth.uid())
    or is_enrolled(id)
    or status = 'active'
  );

create policy courses_admin_all on courses
  for all
  using (is_admin(auth.uid()))
  with check (is_admin(auth.uid()));

create policy course_enrollments_select_self on course_enrollments
  for select
  using (
    is_admin(auth.uid())
    or is_self(student_id)
  );

create policy course_enrollments_admin_all on course_enrollments
  for all
  using (is_admin(auth.uid()))
  with check (is_admin(auth.uid()));

create policy course_recordings_select_access on course_recordings
  for select
  using (
    is_admin(auth.uid())
    or is_enrolled(course_id)
  );

create policy course_recordings_admin_all on course_recordings
  for all
  using (is_admin(auth.uid()))
  with check (is_admin(auth.uid()));

-- ATTENDANCE ------------------------------------------------------------
alter table if exists attendance enable row level security;

drop policy if exists attendance_select_own on attendance;
drop policy if exists attendance_update_moderators on attendance;
drop policy if exists attendance_admin_all on attendance;

create policy attendance_select_access on attendance
  for select
  using (
    is_admin(auth.uid())
    or has_role('qr-moderator')
    or is_self(student_id)
  );

create policy attendance_insert_staff on attendance
  for insert
  with check (
    is_admin(auth.uid())
    or has_role('qr-moderator')
  );

create policy attendance_update_staff on attendance
  for update
  using (
    is_admin(auth.uid())
    or has_role('qr-moderator')
  )
  with check (
    is_admin(auth.uid())
    or has_role('qr-moderator')
  );

create policy attendance_delete_staff on attendance
  for delete
  using (
    is_admin(auth.uid())
    or has_role('qr-moderator')
  );

-- ANNOUNCEMENTS ---------------------------------------------------------
alter table if exists announcements enable row level security;

drop policy if exists announcements_select_public on announcements;
drop policy if exists announcements_admin_all on announcements;

create policy announcements_select_all on announcements
  for select
  using (true);

create policy announcements_admin_all on announcements
  for all
  using (is_admin(auth.uid()))
  with check (is_admin(auth.uid()));

-- VIEW SECURITY ---------------------------------------------------------
alter view if exists v_user_courses set (security_invoker = true);

commit;