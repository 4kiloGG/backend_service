# 21: Admin actions on unknown ids answer 404

**Priority:** 2

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** Approving or rejecting an unknown user, and deactivating an unknown shuffle run, answer 404 instead of reporting success.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [ ] Approve and reject answer 404 `user_not_found` when no profile has that user id, and send no email or notification
- [ ] Deactivate answers 404 `shuffle_run_not_found` for an unknown run
- [ ] Route tests for each
