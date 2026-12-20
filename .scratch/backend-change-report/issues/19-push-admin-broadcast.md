# 19: Push broadcast reaches active accounts

**Priority:** 2

**Blocked by:** 02

**Status:** resolved

**What to build:** `POST /push/admin/broadcast` sends to every active account instead of failing.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [x] Recipients: students with a user id and `account_verified = active` (pending, rejected and disabled accounts get nothing)
- [x] Route test with a stubbed push sender: only active accounts are sent to; no recipients answers 200 with zero sent

## Answer

The recipient query used `.neq("user_id", None)`, which PostgREST sends as `user_id=neq.null`, comparing a uuid with the text "null" (error 22P02). Recipients are now students with `account_verified = active` and a user id. No recipients answers 200 with `success: true` and zero counts. A failure is logged and answers 500 `push_broadcast_failed` instead of returning the raw database error to the client.

Tests: `tests/push/test_push_admin_broadcast.py` (2, push sender stubbed). Checked on the local stack: 200, 4 active accounts, no devices registered so nothing sent.
