# 03: Account status on every request

**Priority:** 1 (security)

**Blocked by:** 02

**Status:** resolved

**What to build:** Only active accounts can use the API. A pending, rejected or disabled account gets 403 `account_not_active` everywhere except reading or updating its own profile and the auth routes, so a token issued before a rejection or disable stops working at once.

Spec: `../spec.md`.

- [x] The current-user dependency reads role and account status in one query and caches both
- [x] Pending, rejected and disabled accounts get 403 `account_not_active` on every other route; the allow-list (own profile read/update, auth routes) lives in one place
- [x] Approving, rejecting or disabling an account clears that user's cache entry, so the change applies immediately in that process
- [x] No `superadmin` check is left anywhere in the code
- [ ] Refresh: if PR #21 has not landed when this starts, the refresh route answers 403 for non-active accounts, 403 `profile_required` for a missing profile and 503 when the status can't be read; otherwise confirm PR #21 does this *(left to PR #21, see Answer)*
- [x] Tests use seam 2: the real current-user dependency with only token decoding stubbed; cover active, pending, rejected, disabled, missing profile, the allow-listed routes, and cache clearing on approve/reject

## Answer

`get_current_user` now loads role and `account_verified` in one query (cached together) and answers 403 `account_not_active` for any status other than active, except on `/profile/me…` and `/auth…` (the allow-list in `security/authz.py`). Approve and reject clear the user's cache entry. A missing status counts as not active. `superadmin` checks removed from the blog router. Only the profile routes decode tokens themselves, and they are exactly the allow-listed paths, so no route skips the check.

Refresh status codes stay with PR #21 (Abinet) to avoid two versions of the same change; with this ticket a refreshed token of an inactive account is refused on every route anyway. Re-check when #21 lands.

Tests: `tests/authz/test_account_status.py` (seam 2, 15 tests). Checked on the local stack with a real token: active 200; after setting the account to rejected, 403 `account_not_active`; `/profile/me` still 200.
