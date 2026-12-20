# Handoff: backend change-report effort (started 2026-12-20)

Read this when you pick up this effort. Update it before you hand off. Keep it to state, not history.

## Where things are

| Thing | Where |
| --- | --- |
| Work branch | `core-architecture` (from `dev-main`, no upstream: push with `git push -u origin core-architecture`) |
| Team's original change report | Google Doc "Shared Tasks Documentation" (task split by person + problems per feature area) |
| Manager-facing proposal doc | Claude Doc "Gibi Gubae backend: what exists, what breaks, what we propose" — https://claude.ai/artifact/H6MK9sPdfh8zyP5Pe72Kf2 |
| Decisions | `docs/adr/`, `docs/open-decisions.md` (Waiting / Decided tables) |
| Vocabulary | `GLOSSARY.md` |
| Mobile app (Expo) | `../mobile_app` (read it to see how the API is really called; mobile fixes are planned separately) |

## How the user wants to work

- **Bugs vs proposals**: bugs found in review get fixed as agreed in chat; they never go in the proposal doc. The proposal doc holds only new features and larger improvements the user brings: research the codebase for each, then write *how it works now / the problem / the proposal*, concise, for a manager.
- **Decisions**: ask in rounds, numbered questions with a recommended answer each (the `grilling` skill format). Record answers in `docs/open-decisions.md` and terms in `GLOSSARY.md` as they settle.
- **Scope**: backend only for now; check the mobile app to see whether a backend rule matches what the app does.
- PRs to `dev-main` only. Their CLAUDE.md asks for agy agents in herdr instead of Claude subagents; if `HERDR_ENV` is unset, do the work in the main session and say so.

## Built on `core-architecture` (pushed; PR #22 to `dev-main`)

- **Local environment**: `Dockerfile` (restored; deleted by accident in `18e1125`), `docker-compose.yml` (api, worker, redis), `.dockerignore`, `supabase/config.jsonc`, `scripts/seed_demo_users.py` (local-only demo accounts), README section, `.env.example` hint.
- **Migration fixes**: the bootstrap migration (`supabase/migrations/20250819000001_bootstrap_dashboard_tables.sql`) (announcements, events, attendance were dashboard-made, never migrated); the attendance migration (`20251106000001_add_course_offering_to_attendance.sql`) restored (emptied by accident in `ada44e0`).
- **Course runs** (`supabase/migrations/20261220000000_add_course_runs.sql`, `services/course_runs.py`, `routers/courses/course_runs_router.py`, `schemas/course_runs.py`, `utils/ethiopian_calendar.py`, `utils/qr_image.py`): run = course + optional `batch_year` (the E.C. year its students joined), taught in an `ec_year`; other batches get `wrong_batch`; open/closed/completed; registration QR `run:<id>`; self-registration; `GET /course-runs/open`; old admin enrollment/offering routes attach to the course's current run; `course:` QR no longer records attendance (400 / 410).
- **Tests**: `tests/fakes/supabase.py`, course-run and calendar tests, `tests/conftest.py` clears the cached `get_settings()` around every test.
- **Spec and tickets**: `.scratch/backend-change-report/spec.md` and `issues/01`–`15`. Resolved: 01 (migrations in `supabase/migrations/`), 02 (test fixtures, `core/clock.py`), 03 (account status on every request), 04 (signed QR, `services/attendance_qr.py`), 05 (check-in rules, one record per run-week), 10 (blog drafts hidden). Each resolved ticket has an `## Answer` with what was built and what was left.
- **API check (2026-12-20)**: every Swagger endpoint was run against the local stack (access rules for all routes, then the whole app flow with responses checked against the OpenAPI schemas). The bugs it found are tickets 16–24, all resolved except 22 (forum comments: waits on PR #20's migration). Decided and fixed after it: course managers and qr-moderators can list and open courses, and moderators can list and open offerings (ticket 25); family reads need sign-in (ticket 26); a Course Week counts if released before the attendance window closes. Validation errors (422) use the error envelope too (ticket 27). Still open: students who scan before staff publish the new week still get last week's record.

## Next

1. **Batch on the student (Q25)**: `students.batch_year` exists but is empty; fill it (backfill + profile/sign-up + admin confirm), add `joined_on` and batch history. Year of study is calculated, never stored.
2. The remaining tickets, in the user's priority order: 12, 09, 13, 14. Ticket 22 is done (PR #20 merged into dev-main on 2026-12-20). Done since: 08 (event QR window), 15 (family fixes), 07 (attendance history; held weeks come from `held_week_numbers`), 06 (manual marking and undo), 11 (comment counts; post `updated_at` triggers ignore count-only updates). The ticket 03 refresh item waits on PR #21. Open review items: `.scratch/backend-change-report/review-2026-12-20.md` (R3, R8, R11-R13 and four questions).
3. Proposals waiting on the team lead (some answers are already recorded under Decided, marked "wait for proposal approval": don't build those until the manager approves the proposal doc): repeat-year requests, graduation, course catalogue per batch, attendance analytics/yearly wrap (proposal doc §3–§6).

## Traps

- Request handlers and dependencies that call Supabase or `httpx`/`requests` must be plain `def`, so FastAPI runs them in its thread pool; an `async def` with blocking calls stalls the single server process (`tests/authz/test_sign_in_does_not_block.py`). Only `routers/auth/confirmation_router.py` is genuinely async.
- Tokens are verified locally against `/auth/v1/.well-known/jwks.json` (`utils/jwt.py`, EC or RSA keys, algorithm from the key). Only tokens with no usable key go to Supabase's `/auth/v1/user`. Review of 2026-12-20: `.scratch/backend-change-report/review-2026-12-20.md`.
- `get_settings()` is `lru_cache`d: a test that changes env vars leaks into later tests unless the cache is cleared (now done in `tests/conftest.py`).
- New migrations go in `supabase/migrations/` with a 14-digit timestamp after the last file, and must be safe to run twice (`if not exists`, drop-then-add for constraints). Check with `npx supabase db reset`, then apply every file again with `psql` to prove it.
- `main.py` maps PostgREST error 23505 to a generic 409; services that need a specific message catch `APIError` themselves (see `services/course_runs.py`).
- Profiles still hold year words (`freshman` … `graduate`) and `students.batch_year` is empty, so `utils/ethiopian_calendar.student_batch_year` works the batch out from `academic_year` (via `normalize_year_of_study`). Remove that fallback once Q25 fills every profile.
- Port 6379 is taken on the user's machine; compose's Redis has no host port on purpose.
- Open PRs: #20 (Josabah) is retargeted to `dev-main`, fixed all review points and was approved on 2026-12-20, but adds its forum migration under the old `migrations/` folder: move it into `supabase/migrations/` when it meets PR #22. #21 (Abinet) still conflicts with `dev-main` in the token refresh function and answers 401 where login answers 403.
- The `login` test fixture overrides `get_current_user`; routes using `get_optional_user` (open to anonymous readers) need seam 2 instead, as in `tests/blog/test_blog_drafts_hidden.py`.

## Deploying dev-main (read before merging PR #22)

- The dev server (`backend-service-dev.onrender.com`) is believed to deploy from `dev-main`. PR #22's code needs every migration in `supabase/migrations/` from `20251213000001` onwards on the hosted database first, or attendance, course, event and post routes answer 500. Running them needs someone with the database password (`supabase db push`); agents don't touch the hosted project.
- `students.account_verified` was added as `NOT NULL DEFAULT 'pending'`. Every request now refuses non-active accounts, so check that existing users were set `active`.
- The current mobile app breaks on: expiring QR codes, events without an end, manual marking without a week. See the mobile contract line in the spec.
