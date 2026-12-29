# Spec: backend change-report fixes

**Status:** ready-for-agent

Branch: work from `core-architecture`; every pull request targets `dev-main`. Vocabulary: `GLOSSARY.md`. Decisions: `docs/adr/0001-attendance-is-per-course-week.md` (with its run-week revision), `docs/adr/0002-course-runs-per-ethiopian-year.md`, and the Decided table in `docs/open-decisions.md`. Rows there marked "wait for proposal approval" are **not** part of this spec.

## Problem Statement

The team's change report and a review of the backend against the mobile app found that several everyday flows are broken or unsafe:

- Pending, rejected and disabled accounts can call every route; the account status is only checked when logging in.
- Attendance QR codes are permanent text, so a photo of the code works from anywhere, at any time, for anyone. A course check-in doesn't check that the student is registered, a record can be stored without a Course Week, and the same student can be counted several times in one week.
- Manual marking needs a `moderator_id` the app has to invent, accepts any student, and can't be undone. course managers can't take attendance at all.
- Students can't see their own attendance history; the app calls a staff-only route and gets 403.
- Event QR codes have no live window, ending times are optional, past events can't be listed, staff have no attendee list, and students can't see that they attended.
- Blog drafts can be read by anyone who knows the slug, and a leftover `superadmin` check remains.
- Forum and blog posts have no comment count, so the app shows 0. A post's author can lock it, and a mismatched comment `post_id` crashes with a 500.
- The admin dashboard has no figures to show.
- Students can't see their own quiz attempts.
- Family placement can put a student in two families, sizes count people who left, inactive families get students, leaders' answers on leave requests are silently ignored, and a student who left a family can never rejoin it.
- Migrations can't be applied by the Supabase CLI as they are laid out.

## Solution

Only active accounts use the app; other accounts can only see and complete their own profile. Attendance is taken with short-lived signed QR codes shown live by staff, only for registered students, only while a meeting or event is live, and counted once per student per run-week or per event. Staff can mark, list and undo attendance with clear rules; students see their own week-by-week history and their event attendance. Events always have an end, a QR live window and an attendee list. Blog, forum, quiz and admin routes return what the app needs (drafts hidden, comment counts, lock rules, dashboard figures, own attempts). Family placement is correct and leaders' answers are visible. Migrations run with the Supabase CLI.

## User Stories

### Accounts

1. As an admin, I want a pending account to be unable to use anything but its own profile, so that unapproved people can't see members' data.
2. As a rejected or disabled user, I want a clear `account_not_active` answer when I open a feature, so that the app can show me why.
3. As a user whose account isn't active, I want to still read and update my own profile, so that the app can show my status.
4. As a pending, rejected or disabled user, I want login and token refresh to answer 403 with my status, so that the app shows the right screen instead of treating me as logged out.
5. As a user whose account was just rejected or disabled, I want my existing token to stop working for app features, so that a rejection takes effect without waiting for the token to expire.
6. As a student whose account was just approved, I want features to open within a few minutes at most, so that I'm not stuck after approval.
7. As an admin, I want token refresh to refuse accounts that aren't active, so that a refreshed session can't outlive a rejection.
8. As a maintainer, I want no `superadmin` role anywhere in the code, so that admin stays the highest role as decided.

### Attendance QR (offerings)

9. As a qr-moderator, admin or course manager, I want an offering QR that changes about every 20 seconds, so that a photo sent to someone at home doesn't work.
10. As a staff member showing the QR, I want each QR response to say when it expires, so that the screen can fetch the next one in time.
11. As a student, I want to scan the live QR and be marked present for this week's meeting, so that I don't queue for a paper list.
12. As a student, I want the app to send only the scanned text, so that I don't have to know my own student id.
13. As a student who scans an old or copied code, I want a clear `qr_expired` or `qr_invalid` answer, so that I know to scan the live screen.
14. As a student who scans an old permanent `offering:<id>` code, I want it refused, so that old printouts stop working.
15. As a student who isn't registered in the run, I want a `not_registered` answer, so that I know to register first.
16. As a student, I want to check in at any offering of a run I'm registered in, so that missing my usual day doesn't cost me the week.
17. As a student who already checked in this week (at any offering of the run), I want a second scan to return my existing record, so that I'm never counted twice.
18. As a student scanning outside the attendance window, I want `attendance_window_closed`, so that I know the meeting isn't live.
19. As a student, I want a scan refused with `no_course_week` when the meeting has no Course Week, so that no record is stored without a week.
20. As a student in a completed run, I want check-in refused with `run_completed`, so that finished runs stay closed.
21. As a course manager, I want to show the QR for my course's offerings, so that I can take attendance without a moderator.

### Manual marking and undo

22. As a qr-moderator, admin or course manager, I want to mark students present for an offering's Course Week, so that students without phones are counted.
23. As a staff member, I want manual marking to require the week, so that every record has a week.
24. As a staff member, I want each student in a manual request reported as marked, already marked or not registered, so that I can see what happened to each.
25. As a staff member, I want the system to record me as the person who marked, without me sending my id, so that the record is trustworthy.
26. As a staff member, I want to undo a record I marked by mistake, so that the list stays correct.
27. As an admin or qr-moderator, I want to mark event attendance by hand, so that people who couldn't scan are counted.
28. As a course manager, I want to be refused when marking event attendance, so that events stay with admins and moderators as decided.

### Attendance history and lists

29. As a student, I want my attendance history with one row per held week of each run I'm registered in, present or absent, so that I can see my record.
30. As a student, I want the events I attended in that history, so that my whole participation is in one place.
31. As a student, I want to filter my history to one run, so that each course card can show its own record.
32. As a staff member, I want attendance lists to show the week of each record and to filter by run, so that I can review a week across offerings.
33. As a course manager, I want to list attendance for my course's offerings, so that I can follow my students.

### Events

34. As an admin, I want every event to have a start and an end, so that its QR can expire.
35. As an admin, I want to set when the event QR opens and closes, defaulting to 12 hours before the start until the end, so that early check-in is possible but nothing after the event.
36. As an admin, I want a QR close time after the event's end to be refused, so that the window always ends with the event.
37. As an admin or qr-moderator, I want an event QR that changes about every 20 seconds, so that event check-in can't be shared remotely.
38. As a student scanning an event QR outside its window, I want `event_qr_not_live`, so that I know check-in isn't open.
39. As a student, I want a second event scan to return my existing record, so that I'm counted once.
40. As an admin or qr-moderator, I want a list of an event's attendees with names, time and method, so that I can report turnout.
41. As a student, I want each event to say whether I attended it, so that the app can show a check mark.
42. As a student, I want to page through past events, newest first, so that I can look back at what happened.
43. As a maintainer, I want events created before this change (with no end) to keep working, so that old data doesn't break.

### Blog

44. As a reader, I want only published posts returned by slug, so that drafts stay private.
45. As an admin, I want to open a draft by its slug, so that I can preview it.
46. As a reader of a deleted post, I want 404, so that removed posts are gone.

### Comment counts

47. As a forum reader, I want each post's comment count in the list and the detail, so that I can see active discussions.
48. As a blog reader, I want each post's comment count in the list and the detail, so that I can see responses.
49. As a reader, I want counts to drop when comments are deleted, so that numbers stay true.
50. As a maintainer, I want existing posts' counts filled in once, so that old posts don't show 0.

### Admin dashboard

51. As an admin, I want one call that returns accounts pending approval, draft blog posts, events in the next 7 days, active students and family leave requests waiting, so that the dashboard shows real numbers.
52. As a non-admin, I want that call refused, so that the figures stay with admins.

### Quizzes

53. As a student, I want to list my own attempts at a quiz with score and time, so that I can see my progress.
54. As a student, I want never to see other students' attempts, so that results stay private.

### Forum

55. As an admin, I want to be the only one who can lock or unlock a post, so that moderation stays with admins.
56. As a post's author, I want a clear 403 when I try to lock my post, so that the app can hide that option.
57. As a client sending a comment whose `post_id` doesn't match the URL, I want a 400, so that the mistake is reported instead of crashing.

### Families

58. As an admin assigning a new student, I want a student already in a family refused, so that nobody is in two families.
59. As an admin, I want family sizes to count only current members, so that new students go to the family that is really smallest.
60. As an admin, I want new students placed only in active families, so that retired families stay empty.
61. As an admin deciding a leave request, I want to see the father's and mother's answers, so that I decide with their view in front of me.
62. As an admin, I want the decision to record when I override a leader's "no", so that it's visible later.
63. As a student who left a family, I want to be able to rejoin it later, so that an old membership doesn't block me.

### Migrations and tests

64. As a developer, I want `npx supabase start` to apply every migration from the repo, in an order that works on a fresh database, so that the local stack needs no scratch copy.
65. As someone who runs migrations by hand in the dashboard, I want a note saying where they moved, so that I don't miss new ones.
66. As a developer, I want every new behaviour tested through the HTTP routes without a live Supabase, so that tests run anywhere.

## Implementation Decisions

### Accounts and roles

- The current-user dependency loads the account status together with the role (one query) and caches both for the existing short TTL. Approving, rejecting or disabling an account clears that user's cache entry in the process that made the change.
- A non-active account (pending, rejected, disabled) gets 403 `account_not_active` everywhere except: reading and updating their own profile, and the auth routes (login, refresh, logout). Keep the allow-list explicit and small, in one place.
- Token refresh refuses non-active accounts with 403, the same way login does. Today the refresh route turns every error into 401, which the app reads as an expired session; it must answer 403 for a non-active account, 403 `profile_required` for a missing profile, and 503 when the status can't be read. Pending users never hold a token in practice (login refuses them and the app shows its pending screen), so the every-request check mainly cuts off tokens issued before a rejection or disable. This is the change in the open PR #21 (`feat/auth-refresh-account-status`); port it onto this branch instead of waiting for that PR, keeping `dev-main`'s refresh structure (auth client, role from `students.role`).
- Remove every `superadmin` check; admin is the highest role.

### Attendance QR codes

- Offering and event QR payloads are signed and short-lived: `att1.<kind>.<target id>.<slot>.<signature>`, where `kind` is `offering` or `event`, `slot` is the 20-second time slot (Unix seconds ÷ 20), and the signature is an HMAC-SHA256 over the rest with a server secret, truncated and URL-safe encoded.
- A scan is accepted when the signature is valid and the slot is the current one or the one before (up to ~40 seconds of tolerance for slow scans). Otherwise `qr_expired` (valid signature, old slot) or `qr_invalid` (anything else, including the old permanent `offering:<id>` and `event:<id>` codes). `course:` codes keep returning `course_qr_is_for_registration`.
- New setting `ATTENDANCE_QR_SECRET`. Startup fails in production without it; development uses a fixed local default.
- The QR routes return the payload, the PNG, and `expires_at` (end of the slot). They don't store anything.
- Who can show QR codes: offering QR → admin, qr-moderator, course_manager. Event QR → admin, qr-moderator.
- The QR check-in request takes only `qr_code`. A `student_id` field, if sent, is ignored (older app builds send an empty string). The student is always the caller.
- Time comes from one module-level clock function so tests can patch it.

### Course check-in rules (ADR-0001 and its revision)

- Order of checks for an offering scan: valid QR → offering exists → its run isn't completed (`run_completed`) → the caller is registered in that run (`not_registered`) → the attendance window is open (`attendance_window_closed`) → a Course Week resolves for this meeting (`no_course_week`, 409).
- "A Course Week resolves" means the latest week of the offering released before its attendance window closes (changed from "at or before the meeting time" on 2026-12-20, so a week published late in the meeting still counts). The current fallback to the earliest week is removed: no released week means `no_course_week`.
- The attendance table gains `run_id` and `week_number`, filled on every course record (QR and manual) and backfilled for existing rows where offering and week are known. A unique index on (student, run, week number) for course records and on (student, event) for event records enforces "counted once"; the service checks first and returns the existing record, and treats a unique-violation race the same way.
- Records with no week (from before this change) stay as history but count towards no week.

### Manual marking and undo

- Manual request: exactly one target, either an offering with a required `week_id` (which must belong to that offering) or an event, plus the student ids. `moderator_id` and the course target are removed.
- Roles: offering target → admin, qr-moderator, course_manager. Event target → admin, qr-moderator.
- Each student must be registered in the offering's run. The response lists every student with an outcome: `marked`, `already_marked`, `not_registered` or `student_not_found`, plus the record when there is one. A completed run is read-only: marking or undoing in it is 409 `run_completed`.
- `recorded_by` is the caller's auth user id.
- Undo: staff with the same roles for that target can delete one attendance record by id (QR or manual). Returns 204; unknown id is 404.

### Attendance history and staff lists

- New `GET /attendance/me`: for each run the student is registered in (optionally one `run_id`), one row per held week number: week number, title, present or absent, and the record's time and method when present. A week is held when at least one offering of the run has that week released and its attendance window for that meeting has ended. Also returns the events the student attended (event, time, method).
- The staff list includes `week_id`, `week_number` and `run_id`, accepts a `run_id` filter, and is open to admin, qr-moderator and course_manager.

### Events

- Events gain `qr_opens_at` and `qr_closes_at`. Create and update require `ends_at` after `starts_at`. Defaults: opens 12 hours before the start, closes at the end. Opens must be before closes, and closes must not be after the end (`qr_window_after_event_end`).
- Existing events with no end are treated as ending 3 hours after their start; the migration fills `ends_at` and the QR window for them on that rule.
- Event check-in outside the window: 403 `event_qr_not_live`.
- New `GET /events/{id}/attendees` (admin, qr-moderator): student name, batch if known, time, method.
- Event responses include `attended` (true or false) for the calling student.
- New `GET /events?when=past` (and `when=upcoming`, the default) with cursor paging; past is newest first. `/events/upcoming` keeps working.

### Blog

- Get by slug returns published, not deleted posts. Admins also get drafts. Others get 404 for drafts. Lookup by id stays admin-only.

### Comment counts

- `comment_count` integer column (default 0) on forum and blog posts, kept by database triggers on comment insert, hard delete, and soft delete or restore (`deleted_at` changing). Backfilled once in the migration. Returned in list and detail responses.

### Admin stats

- New `GET /admin/stats` (admin only): `pending_approvals`, `draft_blog_posts`, `events_next_7_days`, `active_students`, `family_leave_requests_waiting` (open: not resolved, not cancelled). Counts use the database's exact count, not row downloads.

### Quizzes

- New `GET /courses/quizzes/{quiz_id}/attempts/me`: the caller's attempts, newest first, with score, max score and submitted time. The existing list stays staff-only.

### Forum

- Only admins may set `locked`; anyone else sending it gets 403 `lock_admin_only`.
- A comment whose body `post_id` differs from the path gets 400 `post_id_mismatch`.

### Families

- Assigning a new student: refuse with 409 `already_in_family` when the student has an active membership; size families by active members only; consider only active families.
- Deciding a leave request: the admin's decision response includes the father's and mother's answers and `overrode_leaders` (true when an approved request had a leader answer of no). The admin still decides.
- The unique index on family membership becomes partial (only active memberships), so a past membership doesn't block rejoining.

### Migrations

- Move every migration into `supabase/migrations/` with `git mv`, renamed with CLI timestamps that keep today's order, with same-day files ordered so tables come before their policies. New migrations from this spec go there too. The README tells anyone applying migrations by hand where they are now.

## Testing Decisions

- A good test drives one HTTP route with `TestClient` and checks the status, the response body and, where it matters, the stored rows. Tests never reach into private helpers or assert on query shapes.
- **Seam 1 (most tickets):** HTTP routes with the in-memory Supabase fake patched over the service module's client, and the user set through the current-user dependency override. Prior art: the course-run route tests and their fixtures. Extend the fake (new filters such as `gte`/`lt`/`order`, unique indexes, exact counts) when a ticket needs it.
- **Seam 2 (account status):** HTTP routes with the real current-user dependency; only token decoding is stubbed to return a user id, and the fake serves the students row. This tests the status rule itself, not an override.
- **Seam 3 (database):** triggers, unique indexes and migration order are checked against the local Supabase stack: apply the migrations to a fresh database, then exercise the trigger or index with SQL. Record the commands and output in the ticket's PR.
- Time-dependent behaviour (QR slots, attendance and event windows, held weeks) uses the patched clock, never sleeps.
- Each ticket keeps the full suite at "no new failures" against `dev-main`'s failing list (older tests still need a live Supabase).

## Out of Scope

- Everything in the proposal document still waiting for the manager: batches on students, repeat requests, graduation, semester-length runs and batch registration requests, analytics, scorecards, yearly wraps, member IDs, family change requests, event types and the reporting system.
- RSVP for events, reporting forum posts.
- Making the older live-Supabase tests self-contained.
- Mobile app changes (listed below so the mobile team can follow).

## Further Notes

- **Contract changes the mobile app must follow:** send only `qr_code` when scanning; staff QR screens refetch before `expires_at`; manual marking drops `moderator_id`, requires the week, and reads per-student outcomes; students' attendance card uses `/attendance/me`; open blog posts by slug; read `comment_count`; event creation requires an end; the event QR button is also for qr-moderators; the admin course screen uses the run registration QR, not the retired course QR.
- Course runs per batch, the registration QR and self-registration are already built on `core-architecture` (ADR-0002); this spec builds on them.
- PR #20 (forum and pagination fixes, Josabah) and PR #21 (refresh status check, Abinet) touch some of the same code. Check whether they have landed in `dev-main` before starting a ticket in those areas.
