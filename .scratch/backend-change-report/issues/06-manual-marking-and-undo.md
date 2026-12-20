# 06: Manual marking and undo

**Priority:** 2

**Blocked by:** 05

**Status:** resolved

**What to build:** Staff mark students present for an offering's Course Week or for an event and see what happened to each student; they can undo a record. The app no longer sends `moderator_id`.

Spec: `../spec.md`.

- [x] Request: exactly one target, an offering with a required `week_id` belonging to it, or an event; plus student ids. `moderator_id` and the course target are removed
- [x] Roles: offering target → admin, qr-moderator, course_manager; event target → admin, qr-moderator
- [x] Each student is reported as `marked`, `already_marked` or `not_registered` (offering targets), with the record when there is one
- [x] `recorded_by` is the caller's auth user id; course records carry run and week number
- [x] Undo: `DELETE` one attendance record by id, same roles as for its target; 204, or 404 for an unknown id
- [x] Route tests (seam 1) for each outcome and role

## Answer

- `POST /attendance/manual` (`services/attendance.py`): exactly one target, `course_offering_id` with its `week_id` (400 `week_not_in_offering` otherwise) or `event_id`; `moderator_id` and the course target are gone (an old build's `moderator_id` is ignored; a course target is a 422). The response is still a list, one entry per student in request order: `{student_id, outcome, record}` with outcome `marked`, `already_marked` (record = the one that counts, from any offering or by QR), `not_registered` (not in the offering's run; an offering outside any run has nobody registered) or `student_not_found` (unknown id; added so a typo doesn't turn into a 500). Events have no registration. The same student twice in one request is marked once.
- Course records carry `run_id`, `week_number` and `week_id`, so a manual mark and a QR scan count once per run-week. `recorded_by` is the caller's auth user id.
- Roles: offering → admin, qr-moderator, course_manager; event → admin, qr-moderator (course manager gets 403 `insufficient_role`).
- `DELETE /attendance/{id}`: same roles by target; 204, 404 `attendance_not_found`. Removing an event record also removes repeats kept for it (`duplicate_of`).
- A completed run is read-only (decision Q21): marking or undoing in it is 409 `run_completed`, as for QR.
- Also fixed: a scan that found an existing record reported `method: qr` even when staff had marked it by hand; it now reports the stored method.
- Tests: `tests/attendance/test_manual_marking.py` (31). Checked on the local stack: a course manager marked a week (marked / not_registered / student_not_found, then already_marked), was refused for an event; a moderator marked and undid the event; the student's history showed the week present by manual; undo 204/403/404; completed run 409; `recorded_by` equals the caller's auth id.
