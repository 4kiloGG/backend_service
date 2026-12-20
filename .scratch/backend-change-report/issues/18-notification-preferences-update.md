# 18: Changing a notification preference updates it

**Priority:** 2

**Blocked by:** 02

**Status:** resolved

**What to build:** `PUT /notifications/preferences/` changes a preference the user already has instead of failing.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [x] The upsert targets the unique key (`user_id`, `notification_type`)
- [x] A bad type answers 400, not 500
- [x] Route test: set a preference, change it, read it back

## Answer

The upsert had no `on_conflict`, so Postgres matched only on `id` and the second change for a type hit the unique (`user_id`, `notification_type`) key. It now upserts on that key (`services/notifications/preferences/service.py`). The "bad type answers 400" item can't happen through the route: the request schema only accepts the known types and ignores others.

`tests/fakes/supabase.py` gained `upsert(..., on_conflict=...)` with Postgres's id-only default, tested in `tests/fakes/test_fake_supabase.py`. Route tests: `tests/notifications/test_preferences_update.py` (2). Checked on the local stack: two changes in a row both 200, and reading back shows the second value.
