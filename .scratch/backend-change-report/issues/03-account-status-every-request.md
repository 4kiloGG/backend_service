# 03: Account status on every request

**Priority:** 1 (security)

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** Only active accounts can use the API. A pending, rejected or disabled account gets 403 `account_not_active` everywhere except reading or updating its own profile and the auth routes, so a token issued before a rejection or disable stops working at once.

Spec: `../spec.md`.

- [ ] The current-user dependency reads role and account status in one query and caches both
- [ ] Pending, rejected and disabled accounts get 403 `account_not_active` on every other route; the allow-list (own profile read/update, auth routes) lives in one place
- [ ] Approving, rejecting or disabling an account clears that user's cache entry, so the change applies immediately in that process
- [ ] No `superadmin` check is left anywhere in the code
- [ ] Refresh: if PR #21 has not landed when this starts, the refresh route answers 403 for non-active accounts, 403 `profile_required` for a missing profile and 503 when the status can't be read; otherwise confirm PR #21 does this
- [ ] Tests use seam 2: the real current-user dependency with only token decoding stubbed; cover active, pending, rejected, disabled, missing profile, the allow-listed routes, and cache clearing on approve/reject
