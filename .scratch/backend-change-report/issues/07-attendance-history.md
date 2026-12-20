# 07: Student attendance history and staff lists

**Priority:** 2

**Blocked by:** 05

**Status:** ready-for-agent

**What to build:** Students see their attendance week by week for each run they are registered in, present or absent, plus the events they attended. Staff lists show the week and filter by run, and course managers can use them.

Spec: `../spec.md`.

- [ ] `GET /attendance/me` (optional `run_id`): per run, one row per held week number with week title, present/absent, and time and method when present; plus attended events
- [ ] A week is held when an offering of the run has it released and that meeting's attendance window has ended
- [ ] Staff list includes `week_id`, `week_number`, `run_id`, accepts `run_id`, and allows admin, qr-moderator and course_manager
- [ ] Route tests (seam 1) with the patched clock: held vs not-yet-held weeks, present at another offering, events
