# 22: Forum comments work (PR #20)

**Priority:** 1 (forum broken)

**Blocked by:** PR #20

**Status:** resolved

**What to build:** Every forum comment endpoint works once PR #20's forum migration is on `dev-main`.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [x] PR #20 lands on `dev-main`, with its migration moved into `supabase/migrations/` (timestamped) when it meets PR #22
- [x] The API check passes all forum comment steps on a fresh local database
- [x] No code change here unless PR #20 stalls

## Answer

PR #20 merged into dev-main and dev-main was merged into core-architecture. Its forum migration now lives at `supabase/migrations/20251213000001_fix_forum_schema.sql` (renames `forum_comments.parent_comment_id` to `parent_id`, widens the category check; guarded, ran twice locally). On the local stack: a comment and a reply were created, the post's `comment_count` went to 2, a comment with another post's `post_id` got 400, and deleting the reply brought the count to 1.
