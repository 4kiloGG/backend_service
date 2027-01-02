# Agent guide: Gibi Gubae backend (FastAPI + Supabase)

## Branches

- Current work lives on `core-architecture` (cut from `dev-main`). Branch your work from it.
- Every pull request targets `dev-main`. `main` changes only after `dev-main` is verified.

## Before you change anything

- **Picking up this effort**: read `docs/agents/handoff.md` first. It records what was decided, what is built, what is next, and the traps.
- **How the system works**: `docs/architecture.md` for the flows and the coding rules, `docs/data-model.md` before touching tables, `docs/roles-and-permissions.md` before changing who may call a route, `docs/operations.md` for settings, migrations and releases. Update the page your change makes wrong.
- **Domain words**: use the terms in `GLOSSARY.md` (Batch, Course Run, Registration, Offering, Class Meeting, Attendance Record).
- **Decisions**: `docs/adr/` holds settled design decisions. `docs/open-decisions.md` holds questions still waiting on the team lead. Build only what is decided; a waiting row needs the user's answer first.

## Running and testing

- **Running it locally**: "Run it locally" in `README.md` (Supabase CLI plus `docker compose`).
- **New behaviour** is tested through the HTTP routes with FastAPI's `TestClient`, `app.dependency_overrides[get_current_user]` for the user, and the in-memory `tests/fakes/supabase.py` patched over the service module's `get_supabase_client`. `tests/courses/test_course_runs_api.py` is the model.
- Behaviour only real Postgres or PostgREST shows (filter syntax, triggers, constraints) goes in `tests/local_stack/`, which runs against the local stack when `LOCAL_SUPABASE_URL` and `LOCAL_SUPABASE_SERVICE_ROLE_KEY` are set and is skipped otherwise.
- Many older tests call a live Supabase with fake tokens and fail. Compare against `dev-main`'s failing list, not against zero.

## Agent skills

### Issue tracker

Specs and tickets are local markdown under `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Domain docs

Single context: `GLOSSARY.md` and `docs/adr/` at the root. See `docs/agents/domain.md`.
