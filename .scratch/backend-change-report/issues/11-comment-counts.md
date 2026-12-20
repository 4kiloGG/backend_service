# 11: Comment counts on posts

**Priority:** 3

**Blocked by:** 01

**Status:** ready-for-agent

**What to build:** Forum and blog posts carry a `comment_count` that stays correct when comments are added, deleted or soft-deleted, shown in lists and detail.

Spec: `../spec.md`.

- [ ] Migration: `comment_count` (default 0) on forum and blog posts; triggers on comment insert, delete and `deleted_at` changes; backfill; idempotent
- [ ] List and detail responses include `comment_count`
- [ ] Triggers checked on the local stack (seam 3): add, soft delete, restore and hard delete each move the count correctly
- [ ] Route tests (seam 1) for the field in responses
