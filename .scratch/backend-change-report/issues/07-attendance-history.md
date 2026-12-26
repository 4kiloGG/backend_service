# 07: Student attendance history and staff lists

**Priority:** 2

**Blocked by:** 05

**Status:** resolved

**What to build:** Students see their attendance week by week for each run they are registered in, present or absent, plus the events they attended. Staff lists show the week and filter by run, and course managers can use them.

Spec: `../spec.md`.

- [x] `GET /attendance/me` (optional `run_id`): per run, one row per held week number with week title, present/absent, and time and method when present; plus attended events
- [x] A week is held when an offering of the run has it released and that meeting's attendance window has ended
- [x] Staff list includes `week_id`, `week_number`, `run_id`, accepts `run_id`, and allows admin, qr-moderator and course_manager
- [x] Route tests (seam 1) with the patched clock: held vs not-yet-held weeks, present at another offering, events

## Answer

- `GET /attendance/me` (`services/attendance_history.py`): any signed-in user with a student profile. Per registered run: course title, E.C. year, batch, status, `weeks` (week number, title, present, and when present the time, method and the offering attended), `week_count`, `present_count`. Plus `events` attended, newest first, one per event (later duplicates are skipped). `run_id` limits it to one run and leaves events out; a run the student isn't registered in gives 404 `not_registered`.
- Held weeks (`held_week_numbers` in `services/course_curriculum/reader.py`): walks each offering's past meetings and, for each meeting whose attendance window has closed, takes the week check-in used for it (latest published week released before the window closed). The run's held weeks are the union over its offerings. So a week skipped by releasing the next one early is never held, an unpublished week is never held, and a week already attended shows even while its meeting is still on. Check-in and the window share `_meeting_schedule`.
- Records with no run-week (from before run-week counting) don't count towards any week and are left out.
- Staff list: `run_id` filter; records now carry `week_id`, `run_id`, `week_number`; course managers allowed. Exactly one of `run_id`, `course_id`, `course_offering_id`, `event_id`; the 400 code is now `provide_exactly_one_of_run_course_offering_or_event` (the app doesn't read it).
- Tests: `tests/attendance/test_attendance_history.py` (22). Checked on the local stack: a student registered in a run with weeks 1-3 held and week 4 not yet released saw 3 weeks with week 2 present and the event they attended; the filter, `not_registered`, the course manager's staff list and a student's 403 all as expected.
