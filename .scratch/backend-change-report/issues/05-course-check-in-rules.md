# 05: Course check-in rules and run-week counting

**Priority:** 1 (attendance)

**Blocked by:** 01, 04

**Status:** ready-for-agent

**What to build:** Only students registered in the offering's run can check in, never in a completed run, only while the window is open, and only when the meeting has a Course Week. Each student counts once per run per week, whichever offering they attend.

Spec: `../spec.md`.

- [ ] Checks run in this order: valid QR → offering exists → run not completed (`run_completed`) → caller registered in the run (`not_registered`) → window open (`attendance_window_closed`) → Course Week resolves (`no_course_week`, 409)
- [ ] A Course Week resolves only to the latest week released at or before the meeting; the fallback to the earliest week is removed
- [ ] Migration: `attendance.run_id` and `attendance.week_number`, backfilled where offering and week are known; unique index on (student, run, week number) for course records; idempotent
- [ ] A second check-in in the same week, at the same or another offering of the run, returns the existing record (also when two requests race and hit the unique index)
- [ ] Records written by QR always carry offering, week, run and week number
- [ ] Route tests (seam 1) for every refusal, for a second offering in the same week, and for a new week; the migration is applied twice on the local stack (seam 3)
