# Architecture

How the Gibi Gubae backend is built and how its main flows work. Words with a capital letter, such as Course Run, are defined in the [glossary](../GLOSSARY.md).

## The whole system

```mermaid
flowchart LR
  app[Android app] -->|HTTPS + access token| api[FastAPI on Render]
  api -->|service role key| db[(Supabase Postgres)]
  api -->|public key, sign-in only| auth[Supabase Auth]
  api --> files[Supabase Storage]
  api --> expo[Expo Push]
  api --> mail[SMTP email]
  api <-->|messages and webhook| tg[Telegram Bot]
  auth --> smtp[Sign-up and reset emails]
  cron[GitHub Actions] -->|X-Cron-Secret| api
```

- **The app talks only to the API.** It has no Supabase keys. Every rule is enforced in one place, and the database gives its public roles (`anon`, `authenticated`) no rights on any table (migration `20261224000016`).
- **The API is one stateless process.** Everything that must survive a restart is in Postgres. A few short-lived things are kept in memory (see [Limits](#known-limits)).
- **No background worker runs in production.** See [Scheduled jobs](#scheduled-jobs) and [ADR-0005](adr/0005-no-worker-in-production.md).

## Layers

| Layer | Does | Doesn't |
| --- | --- | --- |
| `routers/` | Declares the path, the allowed roles and the response shape; calls one service | Contain rules or queries |
| `services/` | Holds the rules, reads and writes the database, raises `HTTPException` with a short code | Know about HTTP details beyond the error |
| `schemas/` | Validates requests and shapes responses | Touch the database |
| `core/`, `utils/` | Settings, clock, clients, paging, calendar | Know about features |

To follow a feature, open its router, then the service it calls. For example: `routers/attendance/attendance_router.py` → `services/attendance.py` → `services/attendance_qr.py`.

## One request, from start to end

```mermaid
sequenceDiagram
  participant App
  participant API as Router
  participant Authz as security/authz.py
  participant Service
  participant DB as Supabase
  App->>API: request + Bearer token
  API->>Authz: get_current_user
  Authz->>Authz: check the token's signature and expiry
  Authz->>DB: role and account status (kept 5 minutes)
  Authz-->>API: user, or 401 / 403 / 503
  API->>Service: validated input
  Service->>DB: read and write
  Service-->>App: response, or an error envelope
```

1. Middleware gives the request an id and logs its method, path and time.
2. `get_current_user` checks the token, then the role and account status.
3. `require_role(...)` refuses every role that isn't listed.
4. The service applies the rules. The database enforces the ones that must hold even when two requests arrive together.

## Signing in

- **Login, refresh and sign-up** go through `/auth/*` and `/registration/student`, which call Supabase Auth.
- **Access tokens** are checked inside the API against Supabase's published signing keys (`utils/jwt.py`), so a normal request doesn't wait for Supabase Auth.
- **Sign-up** needs an Addis Ababa University address (`@aau.edu.et` or a subdomain). The account starts as `pending` until an admin approves it. Accounts an admin adds can use any address and are active at once.
- **Account status is checked on every request**, not only at login ([ADR-0003](adr/0003-account-status-on-every-request.md)).
- **401 means "sign in again"; 503 means "try later".** The app signs the user out on a 401, so an outage must never answer 401 ([ADR-0006](adr/0006-401-only-when-refused.md)).
- **Password reset**: `POST /auth/password-reset` emails a code, and `/auth/password-reset/confirm` changes the password. The answer never says whether the account exists. Five wrong codes lock that address for 15 minutes.
- **Two Supabase clients** (`core/supabase/client.py`): the service-role client does all database work, and a separate one signs users in. Never sign a user in with the first: it would take on that user's session.

## Courses

```mermaid
flowchart TD
  C[Course: the reusable template] --> R[Course Run: one edition for one Batch]
  R --> G[Registration: a student in the run]
  R --> O[Offering: a weekly time slot]
  O --> W[Course Week 1, 2, 3 ...]
  W --> S[Sessions: content blocks and resources]
  W --> Q[Quiz]
  C --> H[Chapters]
  H --> S
  C --> V[Recordings]
```

- The same Course is taught again each year, so students, QR codes and attendance belong to the **Run** ([ADR-0002](adr/0002-course-runs-per-ethiopian-year.md)).
- A Run is open, closed (no new Registrations) or completed (final). It takes its dates from a Semester, from the whole year or from its own dates, and is completed automatically after its end date unless extended.
- **Registering** is instant: no approval and no seat limit. The student taps a button or scans the Registration QR (`run:<id>`). Another Batch gets `wrong_batch`; a Run without a Batch is open to everyone.
- **Staff can add a whole Batch** (`services/course_registration_requests.py`): register everyone, invite everyone, or invite chosen students, who accept or decline.
- Recordings, resources, weeks and quizzes are only for students registered in the course, plus admins and course managers (`not_registered` otherwise).
- **Quizzes** belong to a Course Week. The pass mark is a percentage of the points. A quiz with no points can't be published.

## Attendance

```mermaid
sequenceDiagram
  participant Staff as Staff phone
  participant API
  participant Student as Student phone
  loop about every 20 seconds
    Staff->>API: get the QR for this Offering or Event
    API-->>Staff: a signed code for the current time slot
  end
  Student->>API: POST /attendance/qr with the scanned code
  API->>API: signature and time slot
  API->>API: run active, student registered, window open, week published
  API-->>Student: checked in (or the existing record)
```

- **The code**: `att1.<kind>.<id>.<time slot>.<signature>`, signed with `ATTENDANCE_QR_SECRET` and valid for 20 to 40 seconds, so a photo of it is soon useless ([ADR-0004](adr/0004-signed-rotating-qr.md)).
- **Courses**: one record per student, Run and week number, whichever Offering they attend ([ADR-0001](adr/0001-attendance-is-per-course-week.md)). The Attendance Window opens `release_offset_minutes` before the class starts and closes `attendance_window_minutes` after it.
- **Events**: one record per student and Event, inside the QR Live Window (by default from 12 hours before the start until the end).
- **By hand**: staff choose from the registered students (`GET /attendance/roster`) and can undo a mark.

| Error | Meaning |
| --- | --- |
| `qr_expired` / `qr_invalid` | Old code / not one of ours |
| `course_qr_is_for_registration` | A Registration QR was scanned to check in |
| `not_registered` | The student isn't in that Run |
| `attendance_window_closed` / `event_qr_not_live` | Too early or too late |
| `no_course_week` / `week_not_published` | Staff haven't published this meeting's week yet |
| `run_completed` | The Run is over |

Figures for students (scorecard, history, yearly wrap) and for staff (analytics) keep courses and events apart. There is no combined score and no ranking, by decision.

## Batches, years and graduation

- A student's **Batch** is the Ethiopian year they joined. Year of Study is worked out from it: current year − Batch + 1.
- **Member ID** `GG-<joining batch>-<number>` is given once by the database and never changes.
- **Repeating a year**: the student asks, an admin approves, and the Batch moves at once. The family and the Member ID stay.
- **Graduation**: after the program length (5 years by default, an admin setting). Graduates can read everything of their own and change nothing. It runs once a year from Sene 30 (7 July).
- All calendar maths is in `utils/ethiopian_calendar.py`. Dates are stored in the Gregorian calendar; years named `ec_year` or `batch_year` are Ethiopian.

## Families

- Admins form families by shuffle, by previewed allocation, or by placing one student. Each commit is one database transaction.
- A student may ask to change family, or to get one. An admin approves and picks the new family.
- A student may ask to leave. The father and mother can answer, and an admin decides.
- The admin is warned, not stopped, when a family would lose its only father or mother.
- A membership that ended keeps its row with `left_at` set. Every "is in this family" check must filter `left_at is null`.

## Notifications

```mermaid
flowchart LR
  F[A feature] --> O[orchestrator.py]
  O --> P{The student's settings}
  P --> A[In-app list]
  P --> B[Push through Expo]
  P --> E[Email through SMTP]
  I[Course invitations] --> T[Telegram bot]
```

- Services ask `services/notifications/orchestrator.py` to deliver a template. It applies each student's settings and sends in batches of 100.
- Large deliveries go to Celery when a broker is configured, which is only the case locally. In production they are sent by the API itself.
- **Telegram** reaches only students who linked it: the app opens `t.me/<bot>?start=<code>`, and the bot's webhook stores the chat.
- A new link in a template also needs a case in the app's `utils/notification-path.ts`.

## Scheduled jobs

GitHub Actions calls the API with a shared secret. Each job claims its row before acting, so a repeated call does nothing twice.

| Workflow | When | Does |
| --- | --- | --- |
| `scheduled-jobs.yml` → `/internal/cron/tick` | Every 15 minutes | Completes finished Runs, creates scheduled reports, sends event reminders |
| `yearly-graduation.yml` → `/internal/cron/graduation` | Daily, 7 to 31 July | Graduates the final year on the first successful call; later calls do nothing |
| `keepalive.yml` → `/health` | Every 5 minutes | Keeps the free Render service awake |

## Reports

Admins choose a source (attendance, students, courses, families, events), columns and filters, and get a PDF, CSV or Excel file. Templates can be saved and scheduled. Every generated file is archived in the database and can't be changed afterwards. The PDFs bundle Noto fonts so Amharic is readable.

## Errors

Every error has the same shape:

```json
{"error": {"code": "403", "message": "wrong_batch"}, "request_id": "..."}
```

- Validation errors (422) add `fields`, one entry per wrong field.
- `message` is either a short code the app turns into a sentence, or a sentence. When you add a code, add its text in the app's `services/api/client.ts`.
- Common database errors become 403, 404, 409 or 422 in `main.py`. Anything unknown stays a 500; find it in the log by `request_id`.

## Rules for writing code here

- **Use plain `def` for endpoints and dependencies that call Supabase.** An `async def` with a blocking call stops the whole server while it waits.
- **Page every read that could pass 1,000 rows** with `read_all` or `read_all_in` (`core/supabase/paging.py`). Supabase cuts longer answers without an error.
- **Change several tables in one database function**, called with `rpc` ([ADR-0007](adr/0007-multi-step-changes-in-the-database.md)).
- **Let the database settle races.** Add a unique index, catch error `23505`, and return the existing row or a 409.
- **Get the time from `core.clock.now()`**, so tests can move it.
- **Forget the cached role** with `invalidate_user_cache` after changing a role or status.
- **List endpoints page with a cursor** (`limit`, `cursor`, `next_cursor`).

## Testing

| Kind | Use it for | Example |
| --- | --- | --- |
| HTTP route + in-memory database + signed-in test user | Almost everything | `tests/courses/test_course_runs_api.py` |
| The same, with the real account check | Role and status rules | `tests/authz/` |
| Local Supabase stack | Triggers, constraints, database functions | `tests/local_stack/` |

The in-memory database is `tests/fakes/supabase.py`; the fixtures `fake_db`, `login`, `clock`, `row_cap` and `after_next_read` are in `tests/conftest.py`. A new database function needs a copy in `tests/fakes/db_functions.py` and a local-stack test of the real one.

## Known limits

- **Roles and disabling accounts have no endpoint**; they are changed with SQL ([how](operations.md#change-a-role-or-disable-an-account)).
- **One server process.** The role cache, rate limits and wrong-code counter are in memory. With two processes, a role change could take up to 5 minutes to reach the other, and limits would be counted separately. Move these to Redis or Postgres first.
- **Large broadcasts run inside the API** and are lost if it restarts halfway.
- **Report files live in the database** and make it grow.
- **Blog and forum posts return author ids, not names.**
- **Leftovers safe to remove**: the unused files under `services/events/`, `services/announcements/` and `services/students/` (the real code is in `services/events.py` and its neighbours), `routers/kifl_info/`, `schemas/.ipynb_checkpoints/`, and `scripts/migrate_legacy_courses.py` once nobody needs it.
