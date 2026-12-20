# 01: Move migrations into supabase/migrations

**Priority:** 1 (first)

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

**What to build:** `npx supabase start` applies every migration straight from the repo on a fresh database, in an order that works, so the local stack no longer runs from a scratch copy. People who apply migrations by hand know where they moved.

Spec: `../spec.md`.

- [ ] Every file in `migrations/` is moved with `git mv` into `supabase/migrations/`, renamed `<14-digit timestamp>_<name>.sql`, keeping today's order
- [ ] Same-day files are ordered so each table is created before the policies, indexes and triggers that use it
- [ ] The bootstrap migration runs right after the first baseline migration
- [ ] On a wiped local stack, `npx supabase db reset` (or `start`) applies all migrations with no errors (paste the output in the PR)
- [ ] Applying every migration a second time against that database also succeeds (they stay idempotent)
- [ ] README's local-setup section and `docs/agents/handoff.md` point at the new folder; the scratch-copy trap is removed from the handoff
- [ ] The README tells anyone applying migrations by hand in the dashboard where they are now
