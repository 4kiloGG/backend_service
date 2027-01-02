# Handoff: backend change-report effort (started 2026-12-20)

Read this when you pick up this effort. Update it before you hand off. Keep it to state, not history.

## Where things are

| Thing | Where |
| --- | --- |
| Work branch | Branch each task from `origin/dev-main` (`fix/<issue>-<name>`), PR into `dev-main`. `core-architecture` is merged and behind; don't build on it. Merged branches are kept, never deleted. |
| Task round (22 Dec) | GitHub milestone "Due 22 Dec"; guide issue #23; tasks #24–#30, mobile_app#14. Task doc PDF: `~/Downloads/Backend tasks due 22 Dec.pdf` |
| Team's original change report | Google Doc "Shared Tasks Documentation" (task split by person + problems per feature area) |
| Manager-facing proposal doc | Claude Doc "Gibi Gubae backend: what exists, what breaks, what we propose" — https://claude.ai/artifact/H6MK9sPdfh8zyP5Pe72Kf2 |
| Decisions | `docs/adr/`, `docs/open-decisions.md` (Waiting / Decided tables) |
| How it all works | `docs/architecture.md`, `docs/data-model.md`, `docs/roles-and-permissions.md`, `docs/operations.md`; the app's are in `../mobile_app/docs/` |
| Vocabulary | `GLOSSARY.md` |
| Mobile app (Expo) | `../mobile_app` (read it to see how the API is really called; mobile fixes are planned separately) |

## How the user wants to work

- **Bugs vs proposals**: bugs found in review get fixed as agreed in chat; they never go in the proposal doc. The proposal doc holds only new features and larger improvements the user brings: research the codebase for each, then write *how it works now / the problem / the proposal*, concise, for a manager.
- **Decisions**: ask in rounds, numbered questions with a recommended answer each (the `grilling` skill format). Record answers in `docs/open-decisions.md` and terms in `GLOSSARY.md` as they settle.
- **Scope**: backend only for now; check the mobile app to see whether a backend rule matches what the app does.
- **Teammate PRs**: when they come in, review (both axes), test (full suite, `tests/local_stack/`, and a live check on the local API), then merge into `dev-main` and close the issue by hand. Update this file with every PR.
- PRs to `dev-main` only. Their CLAUDE.md asks for agy agents in herdr instead of Claude subagents; if `HERDR_ENV` is unset, do the work in the main session and say so.

## Built (all merged into `dev-main`: PR #22 on 2026-12-20)

- **Local environment**: `Dockerfile` (restored; deleted by accident in `18e1125`), `docker-compose.yml` (api, worker, redis), `.dockerignore`, `supabase/config.jsonc`, `scripts/seed_demo_users.py` (local-only demo accounts), README section, `.env.example` hint.
- **Migration fixes**: the bootstrap migration (`supabase/migrations/20250819000001_bootstrap_dashboard_tables.sql`) (announcements, events, attendance were dashboard-made, never migrated); the attendance migration (`20251106000001_add_course_offering_to_attendance.sql`) restored (emptied by accident in `ada44e0`).
- **Course runs** (`supabase/migrations/20261220000000_add_course_runs.sql`, `services/course_runs.py`, `routers/courses/course_runs_router.py`, `schemas/course_runs.py`, `utils/ethiopian_calendar.py`, `utils/qr_image.py`): run = course + optional `batch_year` (the E.C. year its students joined), taught in an `ec_year`; other batches get `wrong_batch`; open/closed/completed; registration QR `run:<id>`; self-registration; `GET /course-runs/open`; old admin enrollment/offering routes attach to the course's current run; `course:` QR no longer records attendance (400 / 410).
- **Tests**: `tests/fakes/supabase.py`, course-run and calendar tests, `tests/conftest.py` clears the cached `get_settings()` around every test.
- **Spec and tickets**: `.scratch/backend-change-report/spec.md` and `issues/01`–`15`. Resolved: 01 (migrations in `supabase/migrations/`), 02 (test fixtures, `core/clock.py`), 03 (account status on every request), 04 (signed QR, `services/attendance_qr.py`), 05 (check-in rules, one record per run-week), 10 (blog drafts hidden). Each resolved ticket has an `## Answer` with what was built and what was left.
- **API check (2026-12-20)**: every Swagger endpoint was run against the local stack (access rules for all routes, then the whole app flow with responses checked against the OpenAPI schemas). The bugs it found are tickets 16–24, all resolved except 22 (forum comments: waits on PR #20's migration). Decided and fixed after it: course managers and qr-moderators can list and open courses, and moderators can list and open offerings (ticket 25); family reads need sign-in (ticket 26); a Course Week counts if released before the attendance window closes. Validation errors (422) use the error envelope too (ticket 27). Still open: students who scan before staff publish the new week still get last week's record.

## Merged since PR #22 (dev-main)

| PR | Issue | What |
| --- | --- | --- |
| #31 | T7 #30 | CI (`.github/workflows/tests.yml`) runs `pytest -m "not live_supabase"` on every PR into `dev-main`; 33 old live tests moved to the in-memory fake |
| #33 | #32 | Unassigned-students filter counts current members only |
| #34 | T3 #26 | Forum lock admin-only (`lock_admin_only`); bulk enrollment reads in chunks of 100 |
| #35 | T1 #24 | `GET /events?when=past`, `GET /events/{id}/attendees`, `attended` flag; `utils/cursor.py` timestamp cursors |
| #36 | T6 #29 | JWKS fetch outside the lock, course-run create race (23505), QR check-in insert-once |
| #37 | T4 #27 | Family allocation commits in one DB transaction (`commit_family_allocation` RPC) |
| #39 | #38 | Follow-ups from those reviews: allocation preview and RPC count current members only (a student who left can be placed again); `completed_at` update chunked by 100 |
| #40 | T2 #25 | `GET /admin/stats` (`services/admin/stats.py`, exact counts) and `GET /courses/quizzes/{id}/attempts/me` |
| #41 | T5 #28 | Push goes to Expo 100 messages per request (`ExpoPushService.send_push_to_users`, used by the orchestrator and `/push/admin/broadcast`); Firebase code removed; `admin_approve.py` logs instead of printing |
| #45 | Q25–Q36 | Batches, repeat years, graduation, member IDs, semesters and course dispatch, scorecards, family change requests, event types, reports (another agent; merged unreviewed, reviewed afterwards in #47) |
| #46 | — | Yearly graduation cron (Sene 30 = 7 July), admin-created students (`POST /admin/students`), report `include_graduated` and bulk attendance report, Telegram linking, inline notifications without Celery |
| #47 | — | Review of #45: `next_member_id` no longer callable with the anon key (migration `20261224000010`); repeat approval refuses a stale batch (`batch_changed_since_request`); analytics, dispatch and graduation reads page past 1,000 rows (`core/supabase/paging.py`) |
| #48 | — | Admin warned when a father or mother leaves a family with no other leader of that role (`services/families/leader_gap.py`; `warnings` on change and leave requests); self-chosen batch limited to the program years (`validate_self_selected_batch`, `batch_year_too_old`) |
| #49 | — | Approving a family change request is one transaction (`approve_family_change_request`, migration `20261224000011`): a failure leaves the student in their old family with the request still pending; a request two admins approve at once is moved once (409 `family_change_request_already_decided`). The fake database now runs `rpc` calls (`tests/fakes/db_functions.py`) |
| #51 | — | Course invitations by Telegram go out after the admin's reply (FastAPI background task), about 25 a second in parallel, waiting out Telegram's 429s. Each invitation saves `telegram_status` (`queued`/`sent`/`failed`/`skipped`), `telegram_error` and `telegram_sent_at` (migration `20261224000012`); the run's invitation list returns `telegram_counts` and now pages past 1,000 rows |
| #52 | — | Student list pages show everyone once, and search and `unassigned_only` look past the first page; every remaining whole-list read pages past 1,000 rows (`active_user_ids` in `services/notifications/recipients.py` is the one source for "everyone active"). Deciding a leave request is one transaction (`decide_family_leave_request`, migration `20261224000013`). A scan before this meeting's week is published is refused (409 `week_not_published`) instead of returning last week's record |
| #56 | — | Copilot's review of PR #50: scheduled jobs and one-time codes claim their row before acting, so overlapping cron runs and repeated webhooks act once; a family-change, repeat-year or leave request decided meanwhile is never overwritten; only students can be graduated; `ENV` is case-insensitive; three cron reads page past 1,000 rows. Event notifications follow the `event_reminders` setting (`NotificationTemplate.preference`); its email default is off, so nobody starts getting event emails. Test helper for races: the `after_next_read` fixture. |
| #58 | — | Recording comments page by time and id, like the other lists; each page boundary used to skip one comment. |
| #62 | — | Recording comments (`GET`/`POST /courses/recordings/{recording_id}/comments`) include `author_name` via batched profile lookup. |
| #65 | — | Event times are converted to UTC on create and update (a mix with and without an offset answered 500); the staff attendance list returns `student_name` and `member_id` |
| #69, #70 | — | Login, `/auth/refresh` and the token check answer 503 when Supabase is unreachable, rate-limited or failing, and 401 only when it refuses the token. The app signs users out on 401, so never answer 401 for an outage. App side: mobile_app #57 (each request belongs to its session) and #58 (stay signed in when a refresh gets no answer) |
| #79 | — | Password reset with an emailed code (`services/auth/password_reset.py`, `supabase/templates/recovery.html`). Five wrong codes lock an email for 15 minutes, counted in memory. The answer never says whether an account exists, so a failed send shows only in the log |
| #80 | — | Quiz pass mark is a percentage (**migration `20261224000015`**, converts once; deploy it with the code). `GET /attendance/roster` (`services/attendance_roster.py`): who can be marked by hand, open to every staff role that may mark |
| #83 | — | A quiz worth 0 points can't be published or attempted, and a published one keeps at least one point (400 `quiz_needs_points`) |
| #84 | — | `/auth/confirm`, the hosted Site URL, reads Supabase's answer after the `#` in the browser; it used to show an error to every student who confirmed |
| #86 | — | Project documentation (architecture, data model, roles, operations, ADR-0003 to 0008, new README) and `scripts/create_test_accounts.py`: accounts for the testers, each with a random password saved outside the repo. Someone with access runs it on the hosted project |
| #88 | — | Only the backend reaches the tables: `anon` and `authenticated` lose every right on them (**migration `20261224000016`**, safe to run again). Tested in `tests/local_stack/test_tables_are_api_only_db.py`, which needs `LOCAL_SUPABASE_ANON_KEY` |
| #89 | — | Admins change roles and disable or enable accounts (Q43, **migration `20261224000017`**, run it before or with the code): `PATCH /admin/students/{id}/role`, `POST …/disable`, `POST …/enable`, `GET …/account` with the log (`services/admin/accounts.py`, database function `change_account`). `GET /students/` returns and filters by `role`. Approve and reject now refuse accounts already decided (409 `account_already_decided`), and a rejection's reason is read from the body, where the app sends it |
| #90 | — | `author_name` on forum posts, forum comments and blog comments (`services/authors.py`) |
| #91 | — | `GET /families/me` returns `my_role`; a father or mother can't answer a leave request that is already closed |
| #92 | — | Staff keep their own student pages: routes where someone acts as a student use `require_min_role("student")`, never `require_role("student", ...)` (`tests/authz/test_staff_are_students_too.py`) |
| #93 | — | Invitations to a run accept member IDs (`services/member_id.py`) |
| #94 | — | `GET /app/version` (public) from `APP_LATEST_VERSION` and `APP_DOWNLOAD_URL`, both optional |
| #95 | — | One rule for a complete profile at login, refresh and on the profile (`services/profile/completeness.py`) |
| #97 | — | `GET /courses/{id}/offerings` gives students only the offerings of the runs they're registered in; staff get all, or their own with `?mine=true` |

## Next

0. **Release state, 2 Jan 2027**: backend #78 is merged into `main` and live on `backend-service-0duc` (its API lists the password reset and roster routes, and public reads answer 200). Reported by the teammate with Supabase access, not checked by agents: migrations `08`-`15` are on the hosted database, and so are the table rights of `16` (run by hand on 2 Jan); custom SMTP, the reset template, the Site URL and `ATTENDANCE_QR_SECRET` are set; the demo passwords are changed. 12 accounts are `pending` and need an admin to check them. mobile_app #61 is on `main` too, and `GOOGLE_SERVICES_JSON` and the FCM V1 key are set in EAS. Left: build the APK (`docs/release.md` in mobile_app) and follow `docs/guides/test-plan.md` on two real phones. Review fixes in #61: mobile_app #63 (the marking form clears the choice when the target changes) and #65 (and when the list fails to load). The app documentation is mobile_app #64.
   - **Next release (not out yet)**: `dev-main` has #87 to #97 and mobile_app `dev` has #66 to #74. The release PRs are open and need a teammate's approval: backend #99, then mobile_app #75. Order: run **migration `20261224000017`** on the hosted database, merge `dev-main` into `main`, then merge the app's `dev` into `main` and build the APK. The app's screens for roles, member-ID invitations and leave answers need that backend.
1. **Hosted state, checked 2027-01-01 with public reads and the cron log only**: backend release #63 is on `main`. `backend-service-0duc.onrender.com` (the address in the app's `eas.json` and in `scheduled-jobs.yml`) works, and the 15-minute job answers `ok` for course runs, reports and event reminders, so `CRON_SECRET` is set on both sides. `backend-service-dev.onrender.com` answers 500 on every endpoint tried that reads the database, while `/health` is fine: someone with Render access should read its log and check its Supabase address, keys and migrations.
2. **Still to confirm by someone with access** (agents don't touch the hosted project): `ENV=production`, the Telegram settings (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_SECRET`, then `scripts/set_telegram_webhook.py` once), and that no real account is stuck on `pending`.
3. **Mobile, the current phase (due 1 Jan 2027)**: five issues for the team about logic, state and API work, not UI: 4kiloGG/mobile_app #18–#22, with setup and rules in the pinned #17. Between them they cover every backend feature the app doesn't use yet. mobile_app PR #16 (event reminders, AAU sign-up) is merged into `dev`; it hasn't been tried on a device.
   - **Mobile week & UI sweep complete (30 Dec)**: M1–M5 (`#31`), remaining backend endpoint wiring (`#34`–`#38`), dead-control/dark-mode cleanup (`#43`), and UX/accessibility Tracks A–O (`#39`–`#54`) are merged into `dev`. Mobile passes `npx tsc --noEmit` (0 errors), Jest **80/80 suites (315/315 tests)**, and `npx expo export --platform android` (6.93 MB Hermes bundle). Backend release #63 is merged into `main`.
   - **Released 1 Jan 2027**: backend #68 and mobile_app #32 are on `main`. Since then only on `dev-main`: #70 (an outage at login is not "wrong password"), #71 (names on leave requests), #72 (a broadcast's result is saved; **migration `20261224000014`**), #73 (an event stays under Upcoming until it ends), #74 (wording of the new-event notice), #75 (the Enrollments tab accepts `GG-` member IDs). They reached `main` with backend #78 on 2 Jan.
   - **Real Android run (1 Jan 2027)**: a release build was driven on an emulator against a local backend as student, admin, course manager and QR moderator. The fixes are in mobile_app #60; #59 names the app "Gibi Gubae" and drops two unused permissions. Both are merged into `dev`. Not covered: a real camera, push, audio. What testers do next is in `docs/guides/test-plan.md`; `student-guide.md` and `staff-guide.md` beside it are the user guides. Q37–Q42 were decided on 1 Jan 2027 (`docs/open-decisions.md`); the app side of Q38, Q40 and Q42 is mobile_app #62, merged into `dev` (checked in a browser, not on a phone). It needs the backend with #79 and #80.
   - **Distribution (decided 2027-01-01)**: an APK shared on Telegram, no stores for now. Build it with the `preview` profile in `eas.json` (`eas build -p android --profile preview`); it points at `backend-service-0duc`. Always build through the same EAS project: Android refuses an update signed with a different key. Before the first public APK: `google-services.json` is git-ignored so `GOOGLE_SERVICES_JSON` must be set in EAS, and the Firebase (FCM V1) key must be uploaded there for push. Phones don't update by themselves, so the API has to keep working with older app versions.
   - **Only if a store release is decided later**: Expo SDK 54 or later (SDK 53 targets Android 15; Google Play wants Android 16), account deletion in the app and on the web, a privacy policy, a 1024×1024 icon.
   - **App since #61**: #66 (admins change roles and disable accounts), #67 (author names; fathers and mothers answer leave requests), #68 (close, reopen, complete a run; invite by member ID; offerings must choose day and time), #69 and #70 (a notice when a newer version is out). #71 (course name on its page, clearer empty schedule), #72 (own class times, uses backend #97), #73 (the splash stays until sign-in is known), #74 (plain words when there is no connection). Checked on an emulator with a local backend, except the spacing in #70 and the wording in #74. Q44 is decided and built in the backend: attendance counts from the day the student started (`services/attendance_start.py`, ADR-0001). The app needs no change.
   - **Small things seen on the phone, not fixed**: admins appear in student lists.
   - **M5** is done and merged into `dev`: mobile_app #23 (`usePagedList`, cache defaults; adds the native `expo-network`, so rebuild the dev client) and #24 (blog, forum, announcements, library, comments, reactions, home). Checked against the local API, not on a device. Query keys are in `services/cache/keys-content.ts`.
   - **M2** is done, merged into `dev` in mobile_app #26 (`589caf0`): course registration (`hooks/useCourseRegistration.ts`), quizzes (`hooks/useWeekQuiz.ts`), recordings and their comments (`hooks/useRecordings.ts`). Checked against the local API, not on a device.
   - mobile_app #25 (merged into `dev`): the app accepts every notification type the API sends, and `utils/notification-path.ts` maps the API's `action_url` links to app routes. Add a case there when a template gets a new kind of link.
4. Open review item R3 (login rate limits on the hosted project).

## Traps

- **Mobile, only visible on a real phone** (Jest and the web preview look fine; `tests/components/PhoneLayout.test.tsx` in mobile_app guards the first five): `style={({ pressed }) => …}` on a `Pressable` needs `cssInterop={false}`; `space-x-*`/`space-y-*` do nothing, use `gap-*`; a scroll area near a text field needs `keyboardShouldPersistTaps="handled"`, also the page behind a pop-up form; every `Modal` needs `onRequestClose` or Android's back button does nothing; icon-only buttons need an `accessibilityLabel`. The `accent*` colours are too pale for text or icons in light mode: use `primary` or `successText` (`tests/theme-contrast.test.ts` checks it). Also: a page drawn through a state flag instead of a route can't be left with back or the tab bar.

- Request handlers and dependencies that call Supabase or `httpx`/`requests` must be plain `def`, so FastAPI runs them in its thread pool; an `async def` with blocking calls stalls the single server process (`tests/authz/test_sign_in_does_not_block.py`). Only `routers/auth/confirmation_router.py` is genuinely async.
- Tokens are verified locally against `/auth/v1/.well-known/jwks.json` (`utils/jwt.py`, EC or RSA keys, algorithm from the key). Only tokens with no usable key go to Supabase's `/auth/v1/user`. Review of 2026-12-20: `.scratch/backend-change-report/review-2026-12-20.md`.
- `get_settings()` is `lru_cache`d: a test that changes env vars leaks into later tests unless the cache is cleared (now done in `tests/conftest.py`).
- New migrations go in `supabase/migrations/` with a 14-digit timestamp after the last file, and must be safe to run twice (`if not exists`, drop-then-add for constraints). Check with `npx supabase db reset`, then apply every file again with `psql` to prove it.
- `main.py` maps PostgREST error 23505 to a generic 409; services that need a specific message catch `APIError` themselves (see `services/course_runs.py`).
- Profiles still hold year words (`freshman` … `graduate`) and `students.batch_year` is empty, so `utils/ethiopian_calendar.student_batch_year` works the batch out from `academic_year` (via `normalize_year_of_study`). Remove that fallback once Q25 fills every profile.
- Port 6379 is taken on the user's machine; compose's Redis has no host port on purpose.
- Big reads must page past PostgREST's 1,000-row cap: use `read_all` / `read_all_in` from `core/supabase/paging.py` (fresh query per page, ordered by `id`; `in_` lists in chunks of 100). Test with the `row_cap` fixture, which makes the fake return at most 1,000 rows.
- Postgres lets everyone execute a new function by default: a `SECURITY DEFINER` function must `revoke ... from public, anon, authenticated` and `set search_path = public` in its migration (see `20261224000010`).
- No Celery worker runs in production: scheduled work goes through `/internal/cron/*` (GitHub Actions + `CRON_SECRET`), and queued notifications send inline when no broker is set.
- `week_not_published` is decided from QR scans made for that week before the current meeting's window (`_week_used_at_earlier_meeting`), not from the timetable, so a week nobody scanned for (a holiday) can still be used. A week taught over two meetings must be marked by hand at the second.
- `Closes #N` does not auto-close issues for PRs into `dev-main` (the default branch is `main`): close each issue by hand after merging.
- The `gh` token lacks the `workflow` scope: pushes that change `.github/workflows/` go over SSH (`git push git@github.com:4kiloGG/backend_service.git <branch>`).
- CI uses placeholder settings (`SUPABASE_URL=http://127.0.0.1:9`); a test that needs a real Supabase must use `tests/local_stack/` or carry `live_supabase`.
- `family_members` allows one *current* row per student and family (partial unique index on `left_at is null`); every "is this student in the family" check must filter `left_at is null`.
- The fake database runs `rpc` calls against in-memory mirrors of the real functions in `tests/fakes/db_functions.py`, rolling every table back if one raises. A new database function needs a mirror there, plus a `tests/local_stack/` test of the real one; a test can swap one out with `db.function(name, fn)`.
- Teammates' PRs come from forks: fetch with `git fetch origin pull/<n>/head:pr<n>`.
- The `login` test fixture overrides `get_current_user`; routes using `get_optional_user` (open to anonymous readers) need seam 2 instead, as in `tests/blog/test_blog_drafts_hidden.py`.

## Deploying dev-main

- The dev server (`backend-service-dev.onrender.com`) is believed to deploy from `dev-main`. Every migration in `supabase/migrations/` from `20251213000001` onwards must be on the hosted database (`supabase db push`, by someone with the database password; agents don't touch the hosted project), or attendance, course, event and post routes answer 500.
- `students.account_verified` defaults to `pending` and every request refuses non-active accounts: check existing users were set `active`.
- `ATTENDANCE_QR_SECRET` must be set on Render.
