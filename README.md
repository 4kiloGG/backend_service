# Gibi Gubae backend

The API behind the Gibi Gubae app: accounts, courses, attendance by QR code, events, families, a blog and forum, a resource library, notifications and reports for a university fellowship.

It is a FastAPI application. Supabase provides the database, sign-in and file storage. The Android app lives in [4kiloGG/mobile_app](https://github.com/4kiloGG/mobile_app) and talks only to this API.

## Documentation

| Read this | To find out |
| --- | --- |
| [Architecture](docs/architecture.md) | How the system fits together and how each main flow works |
| [Data model](docs/data-model.md) | The tables, how they connect, and the rules the database enforces |
| [Roles and permissions](docs/roles-and-permissions.md) | Who can do what |
| [Operations](docs/operations.md) | Environments, settings, releases, scheduled jobs, test accounts, troubleshooting |
| [Glossary](GLOSSARY.md) | What Batch, Course Run, Offering and the other project words mean |
| [Design decisions](docs/adr/) and [decision log](docs/open-decisions.md) | Why things are the way they are, and what is still open |
| [User guides](docs/guides/) | Student guide, staff guide and test plan |
| [Code guide](CODE_GUIDE.md) | How we write code here |
| [Handoff](docs/agents/handoff.md) | Current state, next work and known traps |

New here? Read the glossary, then the architecture, then run the project.

## Run it locally

You need Docker, Node.js (for the Supabase CLI) and Python 3.13.

```bash
npx supabase start            # local database, sign-in and storage; prints the local URL and keys
cp .env.example .env          # then fill in the values listed below
docker compose up --build     # API, notification worker and Redis
```

Put these in `.env`, using the values `npx supabase start` printed (`npx supabase status` shows them again):

| Setting | Value |
| --- | --- |
| `SUPABASE_URL` | `http://127.0.0.1:54321` |
| `SUPABASE_KEY` | the anon key |
| `SUPABASE_SERVICE_ROLE_KEY` | the service role key |

Then create the four demo accounts (admin, course manager, QR moderator, student):

```bash
pip install -r requirements.txt
set -a; source .env; set +a
python scripts/seed_demo_users.py     # local only: it refuses any other database
```

| Open | For |
| --- | --- |
| http://127.0.0.1:8000/docs | Every endpoint, with a form to try it |
| http://127.0.0.1:54323 | Supabase Studio, to look at the database |
| http://127.0.0.1:54324 | The local mailbox: sign-up and reset emails land here, never at a real address |

Stop everything with `docker compose down` and `npx supabase stop`.

Without Docker Compose, run `uvicorn main:app --reload` instead. Large notification batches are then sent by the API itself.

## Test

```bash
python -m pytest -m "not live_supabase"
```

This is what CI runs on every pull request. It uses an in-memory database and never reaches a real one. Tests in `tests/local_stack/` check triggers and database functions; they are skipped unless the local stack is running and these are set:

```bash
export LOCAL_SUPABASE_URL=http://127.0.0.1:54321
export LOCAL_SUPABASE_SERVICE_ROLE_KEY=...   # from npx supabase status
export LOCAL_SUPABASE_ANON_KEY=...
python -m pytest tests/local_stack
```

[Testing](docs/architecture.md#testing) explains which kind of test to write.

## Contribute

1. Branch from `dev-main` and open the pull request into `dev-main`. Nobody pushes to `main` or `dev-main` directly.
2. Add a test for every change in behaviour.
3. Put database changes in a new file in `supabase/migrations/` ([rules](docs/operations.md#database-migrations)).
4. Update the document your change makes wrong, and [`docs/open-decisions.md`](docs/open-decisions.md) if a decision was made.
5. Never commit `.env`, keys or passwords. This repository is public.

`main` is the released version. It changes only through a release pull request that a teammate approves.

## Where things are

```
main.py              app setup, error format, routers
routers/             HTTP endpoints, grouped by feature; who may call them
services/            the rules and the database work
schemas/             request and response shapes (Pydantic)
security/authz.py    who is calling, their role and account status
core/                settings, clock, logging, Supabase clients, paging
utils/               small helpers: Ethiopian calendar, tokens, cursors, QR images
supabase/            migrations, CLI settings, email templates
scripts/             seeding, test accounts, Telegram setup
tests/               tests, the in-memory database, local-stack tests
.github/workflows/   CI and the scheduled jobs
docs/                everything above
```
