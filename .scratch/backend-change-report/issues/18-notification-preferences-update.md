# 18: Changing a notification preference updates it

**Priority:** 2

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** `PUT /notifications/preferences/` changes a preference the user already has instead of failing.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [ ] The upsert targets the unique key (`user_id`, `notification_type`)
- [ ] A bad type answers 400, not 500
- [ ] Route test: set a preference, change it, read it back
