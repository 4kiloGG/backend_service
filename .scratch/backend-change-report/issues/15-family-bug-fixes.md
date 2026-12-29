# 15: Family bug fixes

**Priority:** 2

**Blocked by:** 01, 02

**Status:** resolved

**What to build:** Family placement and leave decisions behave correctly: nobody is in two families, sizes and candidates are right, leaders' answers are visible, and a student can rejoin a family they left.

Spec: `../spec.md`.

- [x] Assigning a new student already in an active family gives 409 `already_in_family`
- [x] Family sizes count active members only (`left_at` null); only active families are candidates
- [x] The admin's leave decision response includes the father's and mother's answers and `overrode_leaders`
- [x] Migration: the family-membership unique index becomes partial (active memberships only); idempotent
- [x] Route tests (seam 1) for each fix; the partial index checked on the local stack (seam 3)

## Answer

- Assigning a new student (`services/families/members.py`): 409 `already_in_family` for a student with a current membership; sizes count current members only; only active families are candidates.
- Leaders' answers (`services/families/leave.py`): new `father_answered_at` and `mother_answered_at` say when each leader answered, so "no" and "no answer yet" differ (both used to be `false`). The admin's decision stores and returns `overrode_leaders` (approved although a leader answered no). Answers given before the migration have no time and don't count as a "no".
- Also fixed (same flow): an admin "no" now closes the request (`resolved_at` set, the student stays). Before, it stayed open forever and, because only one open request is allowed, the student could never ask again.
- Review item R5: leaders see the requests from the family they lead in `GET /families/leave_requests`, besides their own; members see only their own; admins see all.
- Migration `supabase/migrations/20261222000001_family_fixes.sql`: the membership unique index covers current memberships only (`family_members_unique_current_student_per_family`), so a student can rejoin a family they left; the new leave-request columns. Applied twice on the local stack.
- Tests: `tests/families/test_family_fixes.py` (12), `tests/local_stack/test_family_membership_db.py` (2). Checked on the local stack: a father sees and answers a request, the admin's approval records the override, the student is placed again, a second placement is refused.

Not done: the database doesn't yet stop a student from being in two different families at once (the API now refuses it). A unique index on current memberships per student would fail on any data the old bug already doubled, so it needs a look at the hosted data first.
