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

## Built on `core-architecture` (uncommitted at handoff unless git says otherwise)

- **Local environment**: `Dockerfile` (restored; deleted by accident in `18e1125`), `docker-compose.yml` (api, worker, redis), `.dockerignore`, `supabase/config.jsonc`, `scripts/seed_demo_users.py` (local-only demo accounts), README section, `.env.example` hint.
- **Migration fixes**: the bootstrap migration (`supabase/migrations/20250819000001_bootstrap_dashboard_tables.sql`) (announcements, events, attendance were dashboard-made, never migrated); the attendance migration (`20251106000001_add_course_offering_to_attendance.sql`) restored (emptied by accident in `ada44e0`).
- **Course runs** (`supabase/migrations/20261220000000_add_course_runs.sql`, `services/course_runs.py`, `routers/courses/course_runs_router.py`, `schemas/course_runs.py`, `utils/ethiopian_calendar.py`, `utils/qr_image.py`): run = course + optional `batch_year` (the E.C. year its students joined), taught in an `ec_year`; other batches get `wrong_batch`; open/closed/completed; registration QR `run:<id>`; self-registration; `GET /course-runs/open`; old admin enrollment/offering routes attach to the course's current run; `course:` QR no longer records attendance (400 / 410).
- **Tests**: `tests/fakes/supabase.py`, course-run and calendar tests, `tests/conftest.py` clears the cached `get_settings()` around every test.

## Next

1. **Batch on the student (Q25)**: `students.batch_year` exists but is empty; fill it (backfill + profile/sign-up + admin confirm), add `joined_on` and batch history. Year of study is calculated, never stored.
2. The agreed bug fixes (decided rows in `docs/open-decisions.md`): rotating signed attendance QR, one record per course week (ADR-0001), `GET /attendance/me`, manual-marking rules, event QR live window, account status checked on every request, comment counts, etc. Turn them into a spec + tickets with `to-spec` / `to-tickets` under `.scratch/`.
3. Proposals waiting on the team lead (some answers are already recorded under Decided, marked "wait for proposal approval": don't build those until the manager approves the proposal doc): repeat-year requests, graduation, course catalogue per batch, attendance analytics/yearly wrap (proposal doc §3–§6).

## Traps

- `get_settings()` is `lru_cache`d: a test that changes env vars leaks into later tests unless the cache is cleared (now done in `tests/conftest.py`).
- New migrations go in `supabase/migrations/` with a 14-digit timestamp after the last file, and must be safe to run twice (`if not exists`, drop-then-add for constraints). Check with `npx supabase db reset`, then apply every file again with `psql` to prove it.
- `main.py` maps PostgREST error 23505 to a generic 409; services that need a specific message catch `APIError` themselves (see `services/course_runs.py`).
- Profiles still hold year words (`freshman` … `graduate`) and `students.batch_year` is empty, so `utils/ethiopian_calendar.student_batch_year` works the batch out from `academic_year` (via `normalize_year_of_study`). Remove that fallback once Q25 fills every profile.
- Port 6379 is taken on the user's machine; compose's Redis has no host port on purpose.
- Two open PRs: #20 (Josabah, targets `main`, asked to retarget to `dev-main` and drop `superadmin`), #21 (Abinet, conflicts with `dev-main` in the token refresh function).
