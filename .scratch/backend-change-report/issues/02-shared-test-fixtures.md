# 02: Shared test fixtures for route tests

**Priority:** 1 (first)

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

**What to build:** Every route test can set up the in-memory database, sign in as any role and control the clock with shared fixtures, instead of each file building its own. Later tickets only add data and assertions.

Spec: `../spec.md`.

- [ ] Shared fixtures (in `tests/conftest.py` or a fixtures module) provide: the in-memory Supabase fake patched over a given service module, a `as_user(role)` helper using the current-user override, and a controllable clock
- [ ] The fake supports what later tickets need: `gte`, `lte`, `lt`, `gt`, `or_` with the keyset cursor syntax, `order` on several columns, `count="exact"`, `single()` and `maybe_single()` behaviour, unique indexes
- [ ] The course-run tests use the shared fixtures, unchanged in what they assert, and still pass
- [ ] The fake has its own small tests for the new filters
- [ ] Full suite: no new failures against `dev-main` (run both with the same settings)
