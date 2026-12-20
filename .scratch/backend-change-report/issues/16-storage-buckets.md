# 16: Storage buckets exist on every database

**Priority:** 1 (uploads broken)

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** Media and profile photo uploads work on a fresh database, and a storage failure is reported as a server error.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [ ] A migration creates the `media` and `profile-images` buckets (public), doing nothing if they exist
- [ ] `ensure_bucket` uses the storage client's current call (`options={"public": ...}`), logs a failure, and only remembers a bucket that was created or already exists
- [ ] A storage failure during a profile photo upload answers 502 `storage_unavailable`, not 400 `upload_failed`
- [ ] Checked on a fresh local database (`npx supabase db reset`): media upload, profile photo upload and signed URL all work
