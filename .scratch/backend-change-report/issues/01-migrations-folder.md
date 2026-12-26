# 01: Move migrations into supabase/migrations

**Priority:** 1 (first)

**Blocked by:** None (can start immediately)

**Status:** resolved

**What to build:** `npx supabase start` applies every migration straight from the repo on a fresh database, in an order that works, so the local stack no longer runs from a scratch copy. People who apply migrations by hand know where they moved.

Spec: `../spec.md`.

- [x] Every file in `migrations/` is moved with `git mv` into `supabase/migrations/`, renamed `<14-digit timestamp>_<name>.sql`, keeping today's order
- [x] Same-day files are ordered so each table is created before the policies, indexes and triggers that use it
- [x] The bootstrap migration runs right after the first baseline migration
- [x] On a wiped local stack, `npx supabase db reset` (or `start`) applies all migrations with no errors (paste the output in the PR)
- [x] Applying every migration a second time against that database also succeeds (they stay idempotent)
- [x] README's local-setup section and `docs/agents/handoff.md` point at the new folder; the scratch-copy trap is removed from the handoff
- [x] The README tells anyone applying migrations by hand in the dashboard where they are now

## Answer

Moved all 35 files with `git mv` (history kept). `npx supabase db reset` on a fresh local database applied all 35 with no errors; applying every file a second time with `psql` then succeeded after making the four image constraints in `20250826000000_add_blog_forum_tables.sql` drop-then-add. The undated `comment_for_records.sql` is dated 2025-09-21 (the day it was added); it only repeats a table `create_courses_tables` already makes.
