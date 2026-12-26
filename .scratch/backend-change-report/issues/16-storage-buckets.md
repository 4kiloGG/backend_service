# 16: Storage buckets exist on every database

**Priority:** 1 (uploads broken)

**Blocked by:** 02

**Status:** resolved

**What to build:** Media and profile photo uploads work on a fresh database, and a storage failure is reported as a server error.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [x] A migration creates the `media` and `profile-images` buckets (public), doing nothing if they exist
- [x] `ensure_bucket` uses the storage client's current call (`options={"public": ...}`), logs a failure, and only remembers a bucket that was created or already exists
- [x] A storage failure during a profile photo upload answers 502 `storage_unavailable`, not 400 `upload_failed`
- [x] Checked on a fresh local database (`npx supabase db reset`): media upload, profile photo upload and signed URL all work

## Answer

Migration `supabase/migrations/20261221000001_storage_buckets.sql` inserts the `media` and `profile-images` buckets (public, `on conflict do nothing`). `services/media.ensure_bucket` lists the buckets, creates a missing one with `options={"public": ...}` (the old `public=` keyword raised a TypeError that was swallowed), logs failures and retries next time. Media upload and profile photo upload answer 502 `storage_unavailable` when storage fails.

Tests: `tests/media/test_storage_buckets.py` (5). Checked after `npx supabase db reset`: both buckets exist; media upload, profile photo upload and its signed URL return 200.

Note: bucket names in the migration are the defaults; an environment that overrides `MEDIA_BUCKET` or `PROFILE_BUCKET` still relies on `ensure_bucket`.
