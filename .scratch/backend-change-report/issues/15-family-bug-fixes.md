# 15: Family bug fixes

**Priority:** 2

**Blocked by:** 01, 02

**Status:** ready-for-agent

**What to build:** Family placement and leave decisions behave correctly: nobody is in two families, sizes and candidates are right, leaders' answers are visible, and a student can rejoin a family they left.

Spec: `../spec.md`.

- [ ] Assigning a new student already in an active family gives 409 `already_in_family`
- [ ] Family sizes count active members only (`left_at` null); only active families are candidates
- [ ] The admin's leave decision response includes the father's and mother's answers and `overrode_leaders`
- [ ] Migration: the family-membership unique index becomes partial (active memberships only); idempotent
- [ ] Route tests (seam 1) for each fix; the partial index checked on the local stack (seam 3)
