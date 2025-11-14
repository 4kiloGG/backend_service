-- Add week association to attendance for weekly per-offering tracking
alter table if exists public.attendance
  add column if not exists week_id uuid null;

-- Helpful indexes for common query patterns
create index if not exists idx_attendance_offering_week_student
  on public.attendance (course_offering_id, week_id, student_id);

create index if not exists idx_attendance_course_week_student
  on public.attendance (course_id, week_id, student_id);
