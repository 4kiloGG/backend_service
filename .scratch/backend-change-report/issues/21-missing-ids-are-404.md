# 21: Admin actions on unknown ids answer 404

**Priority:** 2

**Blocked by:** 02

**Status:** resolved

**What to build:** Approving or rejecting an unknown user, and deactivating an unknown shuffle run, answer 404 instead of reporting success.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [x] Approve and reject answer 404 `user_not_found` when no profile has that user id, and send no email or notification
- [x] Deactivate answers 404 `shuffle_run_not_found` for an unknown run
- [x] Route tests for each

## Answer

Approve and reject now check that the status update matched a profile and answer 404 `user_not_found` otherwise, before any email, in-app notification or push. The admin routes re-raise `HTTPException` instead of turning every error into a 500. Deactivating a shuffle run checks `family_shuffle_runs` first and answers 404 `shuffle_run_not_found`.

Tests: `tests/admin/test_unknown_ids.py` (5). Checked on the local stack: all three answer 404 for a random id.
