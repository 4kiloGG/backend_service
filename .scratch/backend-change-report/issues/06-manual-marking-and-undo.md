# 06: Manual marking and undo

**Priority:** 2

**Blocked by:** 05

**Status:** ready-for-agent

**What to build:** Staff mark students present for an offering's Course Week or for an event and see what happened to each student; they can undo a record. The app no longer sends `moderator_id`.

Spec: `../spec.md`.

- [ ] Request: exactly one target, an offering with a required `week_id` belonging to it, or an event; plus student ids. `moderator_id` and the course target are removed
- [ ] Roles: offering target → admin, qr-moderator, course_manager; event target → admin, qr-moderator
- [ ] Each student is reported as `marked`, `already_marked` or `not_registered` (offering targets), with the record when there is one
- [ ] `recorded_by` is the caller's auth user id; course records carry run and week number
- [ ] Undo: `DELETE` one attendance record by id, same roles as for its target; 204, or 404 for an unknown id
- [ ] Route tests (seam 1) for each outcome and role
