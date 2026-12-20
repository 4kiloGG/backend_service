# 11: Comment counts on posts

**Priority:** 3

**Blocked by:** 01

**Status:** resolved

**What to build:** Forum and blog posts carry a `comment_count` that stays correct when comments are added, deleted or soft-deleted, shown in lists and detail.

Spec: `../spec.md`.

- [x] Migration: `comment_count` (default 0) on forum and blog posts; triggers on comment insert, delete and `deleted_at` changes; backfill; idempotent
- [x] List and detail responses include `comment_count`
- [x] Triggers checked on the local stack (seam 3): add, soft delete, restore and hard delete each move the count correctly
- [x] Route tests (seam 1) for the field in responses

## Answer

- Migration `supabase/migrations/20261222000002_post_comment_counts.sql`: `comment_count integer not null default 0` on `forum_posts` and `blog_posts`. Triggers `forum_comments_keep_count` and `blog_comments_keep_count` (security definer) move the count on insert, hard delete, soft delete or restore (forum `deleted_at`, blog `is_deleted`) and a change of `post_id`; edits to a comment's text don't touch it. The backfill also repairs wrong counts when run again.
- The posts' `updated_at` triggers now skip an update that only changes `comment_count`, so a new comment doesn't make the post look edited; real edits still move it.
- `comment_count` is in `ForumPost` and `BlogPost`, so every list, detail, create and update response carries it.
- Tests: `tests/posts/test_comment_counts.py` (4, seam 1), `tests/local_stack/test_comment_counts_db.py` (5, seam 3; creates and removes a throwaway auth user because blog comments must belong to a real user). Migration applied three times on the local stack: posts with existing comments were backfilled (deleted ones not counted) and deliberately wrong counts were repaired. Through the API a blog comment moved the count 1 → 2 → 1 with `updated_at` unchanged.
- Forum comments through the API still wait on PR #20 (ticket 22); the triggers don't use the column it renames.
