# 22: Forum comments work (PR #20)

**Priority:** 1 (forum broken)

**Blocked by:** PR #20

**Status:** ready-for-agent

**What to build:** Every forum comment endpoint works once PR #20's forum migration is on `dev-main`.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [ ] PR #20 lands on `dev-main`, with its migration moved into `supabase/migrations/` (timestamped) when it meets PR #22
- [ ] The API check passes all forum comment steps on a fresh local database
- [ ] No code change here unless PR #20 stalls
