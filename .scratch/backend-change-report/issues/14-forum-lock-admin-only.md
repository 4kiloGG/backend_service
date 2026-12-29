# 14: Forum locking admin-only

**Priority:** 3

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** Only admins lock or unlock forum posts; an author who sends `locked` gets a clear 403.

Spec: `../spec.md`.

- [ ] Non-admins sending `locked` get 403 `lock_admin_only`; admins can lock and unlock
- [ ] The `post_id_mismatch` 400 comes from PR #20; if it hasn't landed, add it here
- [ ] Route tests (seam 1)
