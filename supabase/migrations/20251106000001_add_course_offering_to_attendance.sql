-- Attendance enhancements to track course offerings
-- Adds course_offering_id reference and ensures timestamps default to now()

alter table if exists attendance
    add column if not exists course_offering_id uuid references course_offerings(id);

create index if not exists idx_attendance_course_offering on attendance(course_offering_id);
