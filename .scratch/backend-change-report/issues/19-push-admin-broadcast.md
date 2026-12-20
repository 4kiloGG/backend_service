# 19: Push broadcast reaches active accounts

**Priority:** 2

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** `POST /push/admin/broadcast` sends to every active account instead of failing.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [ ] Recipients: students with a user id and `account_verified = active` (pending, rejected and disabled accounts get nothing)
- [ ] Route test with a stubbed push sender: only active accounts are sent to; no recipients answers 200 with zero sent
