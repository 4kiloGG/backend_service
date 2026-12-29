# 02: Shared test fixtures for route tests

**Priority:** 1 (first)

**Blocked by:** None (can start immediately)

**Status:** resolved

**What to build:** Every route test can set up the in-memory database, sign in as any role and control the clock with shared fixtures, instead of each file building its own. Later tickets only add data and assertions.

Spec: `../spec.md`.

- [x] Shared fixtures (in `tests/conftest.py` or a fixtures module) provide: the in-memory Supabase fake patched over a given service module, a `as_user(role)` helper using the current-user override, and a controllable clock
- [x] The fake supports what later tickets need: `gte`, `lte`, `lt`, `gt`, `or_` with the keyset cursor syntax, `order` on several columns, `count="exact"`, `single()` and `maybe_single()` behaviour, unique indexes
- [x] The course-run tests use the shared fixtures, unchanged in what they assert, and still pass
- [x] The fake has its own small tests for the new filters
- [x] Full suite: no new failures against `dev-main` (run both with the same settings)

## Answer

Shared fixtures in `tests/conftest.py`: `fake_db(*modules, tables=...)`, `login(role, user_id=None)` and `clock` (frozen at 2026-12-20 09:00 UTC, a Sunday; `set()`/`advance()`). Services read time through `core/clock.py` (`from core import clock; clock.now()`). The fake gained gt/gte/lt/lte, PostgREST `or_` with nested `and(...)`, exact counts, `single()` (raises PGRST116 like the real client) and `maybe_single()`, and partial unique keys (`unique(..., where=...)`). Course-run and course-QR tests moved onto the fixtures unchanged. Full suite: 119 passed, no new failures against dev-main with the same settings.
