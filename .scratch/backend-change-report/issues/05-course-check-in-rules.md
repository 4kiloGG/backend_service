# 05: Course check-in rules and run-week counting

**Priority:** 1 (attendance)

**Blocked by:** 01, 04

**Status:** resolved

**What to build:** Only students registered in the offering's run can check in, never in a completed run, only while the window is open, and only when the meeting has a Course Week. Each student counts once per run per week, whichever offering they attend.

Spec: `../spec.md`.

- [x] Checks run in this order: valid QR → offering exists → run not completed (`run_completed`) → caller registered in the run (`not_registered`) → window open (`attendance_window_closed`) → Course Week resolves (`no_course_week`, 409)
- [x] A Course Week resolves only to the latest week released at or before the meeting; the fallback to the earliest week is removed
- [x] Migration: `attendance.run_id` and `attendance.week_number`, backfilled where offering and week are known; unique index on (student, run, week number) for course records; idempotent
- [x] A second check-in in the same week, at the same or another offering of the run, returns the existing record (also when two requests race and hit the unique index)
- [x] Records written by QR always carry offering, week, run and week number
- [x] Route tests (seam 1) for every refusal, for a second offering in the same week, and for a new week; the migration is applied twice on the local stack (seam 3)

## Answer

`services/attendance.py` now splits a scan into `_check_in_offering` and `_check_in_event`. The offering path runs the checks in the ticket's order: `run_completed` 409, `not_registered` 403 (also for an offering with no run), `attendance_window_closed` 403, `no_course_week` 409. Then it returns the student's existing record for that run-week, or inserts one carrying offering, week, run and week number. A unique-index clash (`23505`) from a parallel scan returns the existing record.

`services/course_curriculum/reader.py`: the fallback to the earliest week is gone, and the window and release checks read `core.clock`. This also changes `GET` current-session for the app: before the first week is released it shows no week instead of week 1.

Migration `supabase/migrations/20261221000000_attendance_run_week.sql` adds `run_id` and `week_number` (set together, by check constraint), backfills only the earliest record per student per run-week (later duplicates stay as history), and adds the partial unique index `attendance_once_per_run_week`. Applied twice on the local stack with a seeded duplicate: the first record counted, the duplicate and an old weekless record stayed null, and a second insert for the week hit the index.

Tests: `tests/attendance/test_course_check_in.py`, 13 tests on seam 1 with the real window and week code. Checked on the local stack with real tokens: `not_registered`, the existing record returned for an already-counted week, a fresh record with run and week 2, `attendance_window_closed` for an offering not meeting now, and `run_completed`.

Left for ticket 06: manual marking doesn't fill `run_id` and `week_number` yet, so a manual record and a QR scan for the same week can both exist until then.

Open question for the user: a week counts only if it was published by the meeting's start. A week published late, during the meeting, makes scans land on the previous week (returning last week's record) or on `no_course_week`.
