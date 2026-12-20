# Open decisions

Decisions still waiting on the team lead. Each row has a recommendation; once a row is decided, move it to **Decided** with the date and what was chosen.

## Waiting

| # | Topic | How it works now | Recommendation |
| --- | --- | --- | --- |
| Q8 | Blog post links and drafts | The app opens posts by id through a route that looks them up by slug (always 404). Anyone can read a draft by its slug. | `GET /blog/posts/{slug}` returns published posts only; drafts only for admins. The app navigates by slug. Lookup by id stays admin-only. |
| Q9 | Comment counts | Forum and blog posts return no count, so the app shows 0. | A `comment_count` column on forum and blog posts, kept up to date by a database trigger (also on delete), returned in list and detail. |
| Q10 | Admin dashboard figures | No endpoint exists, so the app shows 0. | `GET /admin/stats`: approvals pending, draft blog posts, events in the next 7 days, active students, leave requests waiting. |
| Q11 | Past events | Only `/events/upcoming`. | `GET /events?when=past` with paging. RSVP stays out of scope. |
| Q12 | Quiz attempt history | Only staff can list attempts. | `GET /courses/quizzes/{id}/attempts/me` for the student's own attempts. |
| Q13 | Forum locking | Authors can lock their own posts. | Only admins lock or unlock; an author sending `locked` gets 403. Reporting posts later. |
| Q14 | Automated tests | Most tests need the shared Supabase project and fail on their own. | New behaviour is tested through the HTTP routes with the in-memory Supabase stand-in (`tests/fakes/supabase.py`). Making the old tests self-contained is a separate task. |
| Q17 | Migrations folder | Migrations live in `migrations/` with date-only names; the Supabase CLI expects `supabase/migrations/<timestamp>_name.sql`. | `git mv` them into `supabase/migrations/` with CLI timestamps (same-day files ordered so tables come before their policies). Tell anyone who runs migrations by hand in the dashboard. |
| Q25 | Batch on the student (proposal §1) | Profiles store a year word; no joined date. | Add `batch_year` (E.C.) + `joined_on`; year of study = current E.C. year − batch + 1, computed; returning students pick their batch at sign-up and the admin confirms on approval; batch history table. Convert freshman → 2019, sophomore → 2018, junior → 2017, senior → 2016; `graduate`/empty pick their batch in the app. |
| Q33 | Family change requests (proposal §7) | Students can only ask to leave; admin approval alone completes it and leaves them with no family. Placement is admin-only (shuffle, or "assign new student" picking the smallest family). | One request with three kinds: leave, join, move (e.g. changed campus). Current and new family leaders advise, an admin decides; a move ends the old membership and starts the new one at once; admins can also move a student directly with a note. Batches never limit families. |
| Q34 | Campus (§7) | Nothing records a campus. | Optional campus on students and families, used for family suggestions and the shuffle. **Open:** which campuses exist; does each campus have its own families? |
| — | Course runs: other defaults built on `core-architecture` | — | Q20 E.C. year default = current year; Q21 open → closed → completed (closed can reopen, completed is final); Q22 existing data moved into one 2019 E.C. run per course. *(Built this way; confirm.)* |

## Decided

| Date | Topic | Decision |
| --- | --- | --- |
| 2026-12-20 | Agent instructions file (Q1) | Create `AGENTS.md`. |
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
| 2026-12-20 | Graduates (Q28) | Read-only: own history and yearly wraps; no register, check-in or posts; out of shuffles, broadcasts and active counts. **Wait for proposal approval before building.** |
| 2026-12-20 | Adding a batch to its courses (Q29) | Each semester, per run, the admin picks: register the whole batch automatically, send registration requests to the whole batch, or send requests to selected students (student accepts or declines). Requests go out by push, email (SMTP exists) and Telegram (new: needs a bot and a Telegram username on profiles). **Wait for proposal approval before building.** |
| 2026-12-20 | Scorecard (Q30) | Separate figures only for now; no combined score, no ranking. **Wait for proposal approval before building.** |
| 2026-12-20 | Member ID (Q31) | An ID that identifies the batch, with the year shown: recommended `GG-<joining batch>-<number>` issued once and never changed, displayed as "GG-2016-0042 · Batch 2017 · Year 4" (repeaters keep their number). Format `GG-<batch>-<number>` confirmed. **Wait for proposal approval before building.** |
| 2026-12-20 | Semester-length runs (Q32) | Most courses last one semester; a run takes its dates from the semester, exceptions span both or set their own; completed automatically after its end date unless extended. Admins set each year's semester dates, once per E.C. year. **Wait for proposal approval before building.** |
| 2026-12-20 | Family bugs (fix) | `assign_new_student` (`services/families/members.py`): refuse a student who already has an active membership (409), count only active members (`left_at` null) when sizing families, and choose only active families. Leave requests (`services/families/leave.py`): a leader's "no" is recorded but ignored, since admin approval alone completes the request; the admin decision must show both leaders' answers, and the response says whether the admin overrode them. Rejoining: the unique index `family_members (family_id, student_id)` blocks a student who left from ever rejoining that family; make it unique only for active memberships (`where left_at is null`). |
| 2026-12-20 | Branches | All PRs target `dev-main`; current work lives on `core-architecture`; `main` protected until `dev-main` is verified. |
