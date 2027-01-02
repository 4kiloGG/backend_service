# Open decisions

Decisions still waiting on the team lead. Each row has a recommendation; once a row is decided, move it to **Decided** with the date and what was chosen.

## Waiting

| # | Topic | How it works now | Recommendation |
| --- | --- | --- | --- |
| — | Course runs: other defaults built on `core-architecture` | — | Q20 E.C. year default = current year; Q21 open → closed → completed (closed can reopen, completed is final); Q22 existing data moved into one 2019 E.C. run per course. *(Built this way; confirm.)* |

## Decided

| Date | Topic | Decision |
| --- | --- | --- |
| 2027-01-02 | Sign-up email format | Students sign up only with the address AAU gives a student: `name.ugr-1234-16@aau.edu.et`. Other AAU addresses, subdomains and `+` addresses are refused. Admins can create accounts with any email. Replaces the 2026-12-24 rule; existing accounts are not affected. |
| 2027-01-02 | Attendance of late joiners (Q44) | Attendance counts only from the day the student started: classes from their registration in the run, events from the creation of their account. What they attended earlier still counts as present. The same rule in the history, scorecard, yearly wrap, analytics and reports ([ADR-0001](adr/0001-attendance-is-per-course-week.md)). |
| 2027-01-02 | Roles and accounts (Q43) | Admins change roles and disable or enable accounts in the app. Each change is logged, nobody changes their own account, and an admin always remains. |
| 2027-01-01 | iPhone users (Q37) | A separate Telegram mini app, published later. Not started. |
| 2027-01-01 | Forgotten passwords (Q38) | The student resets it alone: enter the student email, verify with an emailed code, choose a new password. Built: `POST /auth/password-reset` and `/auth/password-reset/confirm`. |
| 2027-01-01 | Guide language (Q39) | English is the main language. An Amharic student guide is a draft the team reviews: `docs/guides/student-guide-am.md`. |
| 2027-01-01 | Manual marking (Q40) | Course managers and QR moderators mark by hand in the app too. They choose from the students registered in the run (`GET /attendance/roster`), never from the full student list. Events stay with admins and QR moderators. |
| 2027-01-01 | First testers (Q41) | About 5 to 10 people. The team helps them and gives them test accounts. |
| 2027-01-01 | Quiz pass mark (Q42) | A percentage of the quiz's points, 0 to 100. Migration `20261224000015` converts existing quizzes. |
| 2027-01-01 | App distribution | No app stores for now: the Android app is packaged as an APK and shared on Telegram. Store-only work (Expo SDK upgrade for store rules, account deletion, listing, privacy forms) waits until a store release is decided. |
| 2026-12-20 | Agent instructions file (Q1) | Create `AGENTS.md`. |
| 2026-12-20 | Staff finding courses | course_manager and qr-moderator can list and open courses; qr-moderator can also list and open offerings. |
| 2026-12-20 | Family reads | Public reading of families and their members is not intended: all family reads need sign-in. |
| 2026-12-20 | Late-published weeks | A Course Week counts for a meeting if it is released before the attendance window closes. |
| 2026-12-20 | PR #20 | Approved. |
| 2026-12-20 | Attendance QR (Q2) | Signed, expiring QR that changes every ~20 s; static `offering:<id>` codes rejected immediately. |
| 2026-12-20 | Who takes attendance (Q4) | admin, qr-moderator and course_manager. |
| 2026-12-20 | Student attendance history (Q5) | `GET /attendance/me`, one row per past meeting, present or absent. |
| 2026-12-20 | Manual marking (Q6) | Requires a week and registered students; drop `moderator_id`; add undo. |
| 2026-12-20 | Course registration (Q3a) | Instant, no approval, no seat limit; register by button or by the run's QR. |
| 2026-12-20 | Which offering (Q3b) | A registered student can attend any offering of the run. |
| 2026-12-20 | Event QR window (Q3c) | Admin sets start and end; QR live by default from 12 h before the start until the end, never after it. |
| 2026-12-20 | Event roles (Q3d) | admin and qr-moderator run the QR and manual marking; only admin creates, edits, deletes events. |
| 2026-12-20 | Event attendance visibility (Q3e) | Attendee list for staff, "I attended" for students; designers own the UI. |
| 2026-12-20 | Superadmin (Q15) | No superadmin role; admin is the highest. |
| 2026-12-20 | Test environment (Q16) | Local Supabase via the Supabase CLI in Docker, plus Docker Compose for the API, worker and Redis. |
| 2026-12-20 | Batch instead of year group | Students are identified by the E.C. year they joined (batch); runs, QR codes and reports use the batch. Replaces Q19 and Q23 (year groups). |
| 2026-12-20 | Course runs by batch (Q24) | A run is course + batch (`batch_year`, null = open to everyone) taught in an E.C. year; other batches get `wrong_batch`. Built on `core-architecture`. |
| 2026-12-20 | Repeat takes effect (Q26) | At once on approval; the student registers in the new batch's runs straight away (registration is open all year). |
| 2026-12-20 | Repeat and family (Q26) | The student keeps their family when a repeat moves them to a new batch; batches never limit families (no enforcement). |
| 2026-12-20 | Program length (Q27) | One length for every student, 5 years by default. Courses are short religious courses, not department programs. |
| 2026-12-20 | Course length | Most courses last one semester; plan for exceptions (longer or custom-dated runs). See Q32. |
| 2026-12-20 | Graduates (Q28) | Read-only: own history and yearly wraps; no register, check-in or posts; out of shuffles, broadcasts and active counts. |
| 2026-12-20 | Adding a batch to its courses (Q29) | Each semester, per run, the admin picks: register the whole batch automatically, send registration requests to the whole batch, or send requests to selected students (student accepts or declines). Requests go out by push, email (SMTP exists) and Telegram (new: needs a bot and a Telegram username on profiles). |
| 2026-12-20 | Scorecard (Q30) | Separate figures only for now; no combined score, no ranking. |
| 2026-12-20 | Member ID (Q31) | An ID that identifies the batch, with the year shown: recommended `GG-<joining batch>-<number>` issued once and never changed, displayed as "GG-2016-0042 · Batch 2017 · Year 4" (repeaters keep their number). Format `GG-<batch>-<number>` confirmed. |
| 2026-12-20 | Semester-length runs (Q32) | Most courses last one semester; a run takes its dates from the semester, exceptions span both or set their own; completed automatically after its end date unless extended. Admins set each year's semester dates, once per E.C. year. |
| 2026-12-20 | Family bugs (fix) | `assign_new_student` (`services/families/members.py`): refuse a student who already has an active membership (409), count only active members (`left_at` null) when sizing families, and choose only active families. Leave requests (`services/families/leave.py`): a leader's "no" is recorded but ignored, since admin approval alone completes the request; the admin decision must show both leaders' answers, and the response says whether the admin overrode them. Rejoining: the unique index `family_members (family_id, student_id)` blocks a student who left from ever rejoining that family; make it unique only for active memberships (`where left_at is null`). |
| 2026-12-20 | Family change requests (Q33) | A student asks to change family (or to get one) with a reason; an admin approves and assigns the new family, or rejects with a note. On approval the old membership ends and the new one starts at once. No campus field. |
| 2026-12-20 | Blog post links and drafts (Q8) | `GET /blog/posts/{slug}` returns published posts only; drafts only for admins. The app navigates by slug. Lookup by id stays admin-only. |
| 2026-12-20 | Comment counts (Q9) | A `comment_count` column on forum and blog posts, kept up to date by a database trigger (also on delete), returned in list and detail. |
| 2026-12-20 | Admin dashboard figures (Q10) | `GET /admin/stats`: approvals pending, draft blog posts, events in the next 7 days, active students, leave requests waiting. |
| 2026-12-20 | Past events (Q11) | `GET /events?when=past` with paging. RSVP stays out of scope. |
| 2026-12-20 | Quiz attempt history (Q12) | `GET /courses/quizzes/{id}/attempts/me` for the student's own attempts. |
| 2026-12-20 | Forum locking (Q13) | Only admins lock or unlock; an author sending `locked` gets 403. Reporting posts later. |
| 2026-12-20 | Automated tests (Q14) | New behaviour is tested through the HTTP routes with the in-memory Supabase stand-in (`tests/fakes/supabase.py`). Making the old tests self-contained is a separate task. |
| 2026-12-20 | Migrations folder (Q17) | `git mv` them into `supabase/migrations/` with CLI timestamps (same-day files ordered so tables come before their policies). Tell anyone who runs migrations by hand in the dashboard. |
| 2026-12-20 | Batch on the student (proposal §1) (Q25) | Add `batch_year` (E.C.) + `joined_on`; year of study = current E.C. year − batch + 1, computed; returning students pick their batch at sign-up and the admin confirms on approval; batch history table. Convert freshman → 2019, sophomore → 2018, junior → 2017, senior → 2016; `graduate`/empty pick their batch in the app. |
| 2026-12-23 | Proposal doc approval | Manager approved the proposals (Q25–Q33, plus Q35/Q36 in principle). Build order starts with Q25 (batch on the student + history), then proceeds through the rest in order. |
| 2026-12-24 | Event types (Q35) | Admin-managed list seeded with 6 defaults: Fellowship, Bible Study, Conference, Workshop, Retreat, Service. |
| 2026-12-24 | Reporting system (Q36) | Core reports (Attendance, Students/Batches, Courses, Families, Events) in PDF/CSV/Excel, Unicode/Amharic-safe with optional stamp/signature footer. |
| 2026-12-24 | Public reads (Q-a) | Forum and resource library reads require sign-in; announcements and events remain public. |
| 2026-12-24 | /metrics in production (Q-b) | Disabled in production (ENV=production returns 404); remains available in development/test. |
| 2026-12-24 | Course content access (Q-c) | Course recordings, recording comments/reactions, course resources, and course curriculum reads are restricted to students registered in that course (plus staff: admin and course_manager). Unregistered students receive 403 not_registered. |
| 2026-12-24 | Registration email domain (AAU only) | Student registration accepts only Addis Ababa University (aau.edu.et) email addresses (exact domain @aau.edu.et or official subdomain *.aau.edu.et, case-insensitive). Enforced on both backend and mobile. |
| 2026-12-24 | Event reminders (Q-d) | Admins configure scheduled reminder offsets (in minutes before start, default [1440] = 1 day before, or [] for none) when creating or editing an event. Due reminders are dispatched once per (event, offset, scheduled_for) to active students via Celery task and admin endpoint. |
| 2026-12-24 | Scheduled jobs runner | GitHub Actions cron (every 15 min) calls POST /internal/cron/tick with X-Cron-Secret (CRON_SECRET) to run course-run auto-completion (Q32), scheduled reports (Q36), and due event reminders (Q-d). |
| 2026-12-24 | Automatic graduation | Once a year from Sene 30 (always 7 July): a GitHub Actions cron (`yearly-graduation.yml`, daily 7–31 July) calls `POST /internal/cron/graduation`; the backend graduates students in their final year (program length, 5 by default) on the first call of the E.C. year and ignores later calls. No Celery. |
| 2026-12-24 | Admin-created students | Admins add students with any email (`POST /admin/students`), active at once; only self-registration requires an AAU email. |
| 2026-12-24 | Attendance report and graduates | `include_graduated` filter: defaults to yes for a past E.C. year and no for the current year or all years. |
| 2026-12-24 | Telegram delivery | Students link Telegram in the app: a one-time `t.me/<bot>?start=<code>` link (15 minutes), the bot webhook stores the chat id. Unlinked students get no Telegram messages. |
| 2026-12-24 | Notifications without Celery | When no broker is configured, deliveries over 100 recipients are sent inline in batches instead of being queued to nothing. |
| 2026-12-24 | Moving a family leader | A father or mother may still move or leave; the admin is warned (`warnings: ["family_left_without_father"]` or `_mother`) on the waiting request and in the approval reply when no other leader of that role stays. Not refused. |
| 2026-12-24 | Self-chosen batch | A student choosing their own batch (sign-up or profile) may pick only the years still in the program: current E.C. year back to program length − 1 (2015–2019 in E.C. 2019 with 5 years). Older gives 400 `batch_year_too_old`. Admins may set any batch. |
| 2026-12-24 | Family move | Approving a family change request ends the old membership, joins the new family and approves the request in one transaction (`approve_family_change_request`); if any step fails, nothing changes. |
| 2026-12-25 | Scanning before the week is published | Refused with `week_not_published`; the student scans again once staff publish the week. A week nobody has scanned for yet still counts. |
| 2026-12-25 | Deciding a leave request | Closing the request and ending the membership happen together or not at all. |
| 2026-12-24 | Telegram invitations | Sent after the admin's reply, in parallel under Telegram's rate limit; each invitation saves its result, and the run's list shows the counts. |
| 2026-12-20 | Same-week check-ins | One record per student per run per week number; a second check-in that week (any offering) returns the existing record. See ADR-0001 revision. |
| 2026-12-20 | Test seams for the spec | (1) HTTP routes + in-memory fake + overridden user; (2) HTTP routes with the real token check, only token decoding stubbed (account status); (3) triggers and migrations against the local Supabase stack. Time via a patched clock. |
| 2026-12-20 | Branches | All PRs target `dev-main`; current work lives on `core-architecture`; `main` protected until `dev-main` is verified. |
