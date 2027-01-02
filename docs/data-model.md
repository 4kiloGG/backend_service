# Data model

The database is Postgres, hosted by Supabase. The migrations in `supabase/migrations/` are the source of truth; this page explains the shape and the rules you can't see from a column name. To read the live structure, open Supabase Studio at http://127.0.0.1:54323.

**Conventions**

- Ids are UUIDs, and times are stored in UTC.
- `ec_year` and `batch_year` are Ethiopian years. All other dates are Gregorian.
- `user_id` is the sign-in account (`auth.users`). `student_id` is the profile (`students`). They are different ids for the same person, and mixing them up is the most common mistake.

## People

```mermaid
erDiagram
  AUTH_USERS ||--|| STUDENTS : "user_id"
  STUDENTS ||--o{ STUDENT_BATCH_HISTORY : "every batch change"
  STUDENTS ||--o{ REPEAT_YEAR_REQUESTS : asks
  STUDENTS ||--o{ TELEGRAM_LINK_CODES : links
  STUDENTS {
    uuid id
    uuid user_id
    text role
    text account_verified
    int batch_year
    text member_id
  }
```

| Table | Holds |
| --- | --- |
| `students` | Every person, staff included: profile, `role`, account status (`account_verified`), Batch, Member ID, graduation, Telegram |
| `student_batch_history` | Each change of Batch, who made it and why |
| `account_changes` | Each change of role or account status made in the app: who, when and why. Written only by the function `change_account` |
| `repeat_year_requests` | Requests to repeat a year |
| `member_id_sequences` | The last Member ID number given in each Batch |
| `telegram_link_codes` | One-time codes for linking Telegram, stored hashed |
| `fellowship_settings` | Key and value settings, such as the program length |

## Courses

```mermaid
erDiagram
  COURSES ||--o{ COURSE_RUNS : "is given as"
  SEMESTERS |o--o{ COURSE_RUNS : dates
  COURSE_RUNS ||--o{ COURSE_ENROLLMENTS : has
  COURSE_RUNS ||--o{ COURSE_OFFERINGS : meets
  COURSE_RUNS ||--o{ COURSE_REGISTRATION_REQUESTS : invites
  COURSE_OFFERINGS ||--o{ COURSE_WEEKS : has
  COURSE_WEEKS ||--o{ COURSE_CHAPTER_SESSIONS : contains
  COURSES ||--o{ COURSE_CHAPTERS : has
  COURSE_CHAPTERS ||--o{ COURSE_CHAPTER_SESSIONS : "taught in"
  COURSE_CHAPTER_SESSIONS ||--o{ COURSE_SESSION_BLOCKS : has
  COURSE_SESSION_BLOCKS ||--o{ COURSE_SESSION_RESOURCES : has
  COURSE_WEEKS ||--o| COURSE_WEEK_QUIZZES : has
  COURSE_WEEK_QUIZZES ||--o{ COURSE_WEEK_QUIZ_QUESTIONS : has
  COURSE_WEEK_QUIZZES ||--o{ COURSE_WEEK_QUIZ_ATTEMPTS : answered
  COURSES ||--o{ COURSE_RECORDINGS : has
  COURSE_RECORDINGS ||--o{ RECORDING_COMMENTS : has
```

| Table | Holds |
| --- | --- |
| `courses` | The reusable Course: code, title, description |
| `course_runs` | One edition for one Batch. An empty `batch_year` means open to everyone |
| `semesters` | The dates of each semester, set once per Ethiopian year |
| `course_enrollments` | Registrations. Belongs to a run; `course_id` is kept for older reads |
| `course_registration_requests` | Invitations, their answers and the Telegram delivery result |
| `course_offerings` | The weekly slot: day, time, timezone and how long check-in stays open |
| `course_weeks` | The numbered weeks of an Offering, and whether each is published |
| `course_chapters`, `course_chapter_sessions`, `course_session_blocks`, `course_session_resources` | The content |
| `course_week_quizzes`, `course_week_quiz_questions`, `course_week_quiz_attempts` | Quizzes. `passing_score` is a percentage |
| `course_recordings`, `recording_comments` | Audio recordings and their comments |

## Attendance and events

```mermaid
erDiagram
  STUDENTS ||--o{ ATTENDANCE : "was present"
  COURSE_RUNS |o--o{ ATTENDANCE : "in week_number"
  EVENTS |o--o{ ATTENDANCE : at
  EVENT_TYPES |o--o{ EVENTS : groups
  EVENTS ||--o{ EVENT_REMINDER_LOGS : "reminders sent"
```

| Table | Holds |
| --- | --- |
| `attendance` | One row per person present. Either a course (`run_id`, `week_number`, `course_offering_id`, `week_id`) or an event (`event_id`). `method` says QR or by hand, and `recorded_by` says who marked it |
| `events`, `event_types` | Events, their QR Live Window and reminder times |
| `event_reminder_logs` | Which reminders have been sent, so none is sent twice |

There is no row for an absence. It is worked out from the weeks held since the student registered (`course_enrollments.enrolled_at`, see [ADR-0001](adr/0001-attendance-is-per-course-week.md)).

## Families

```mermaid
erDiagram
  FAMILIES ||--o{ FAMILY_MEMBERS : has
  STUDENTS ||--o{ FAMILY_MEMBERS : "belongs, now or before"
  FAMILIES ||--o{ FAMILY_LEAVE_REQUESTS : receives
  STUDENTS ||--o{ FAMILY_CHANGE_REQUESTS : asks
  FAMILY_SHUFFLE_RUNS ||--o{ FAMILIES : created
  APOSTLES |o--o{ FAMILIES : groups
```

| Table | Holds |
| --- | --- |
| `families`, `apostles` | Families and the groups above them |
| `family_members` | Membership with a `role`. `left_at` is empty for current members |
| `family_shuffle_runs` | Each shuffle or allocation, with its seed and settings |
| `family_leave_requests`, `family_change_requests` | Requests and their decisions |
| `leader_candidate_submissions` | Students proposed as father or mother |

## Community, notifications and reports

| Tables | Hold |
| --- | --- |
| `announcements` | Announcements |
| `blog_posts`, `blog_comments`, `forum_posts`, `forum_comments` | Posts and comments. `comment_count` on a post is kept by a trigger |
| `reactions` | One reaction per person on each thing |
| `resources`, `resource_assets`, `academic_meta` | The resource library |
| `notifications`, `notification_preferences`, `device_tokens` | The in-app list, each person's settings, and phones for push |
| `broadcast_history` | Broadcasts and their results |
| `report_templates`, `report_archives` | Saved reports, and every file ever generated |

## Rules the database enforces

These hold even if two requests arrive together or the code has a bug.

| Rule | How |
| --- | --- |
| One attendance row per student, run and week number | Unique index `attendance_once_per_run_week` |
| One attendance row per student and event | Unique index `attendance_once_per_event` |
| One registration per student and run | Unique index on `course_enrollments` |
| One run per course, year, Batch and semester | Unique index `idx_course_runs_unique` |
| One waiting request per student (repeat, family change) and per run (invitation) | Partial unique indexes on `status = 'pending'` |
| One current membership per student in the same family | Partial unique index on `left_at is null` |
| An active student with a Batch has a Member ID | Trigger on `students` |
| A generated report never changes | Trigger on `report_archives` |
| An event always has a QR window | Trigger on `events` |
| Family moves, allocations and leave decisions happen completely or not at all | Functions called with `rpc` ([ADR-0007](adr/0007-multi-step-changes-in-the-database.md)) |

Being in only one family at a time is checked by the API, not by an index.

## File storage

| Bucket | Holds | Setting |
| --- | --- | --- |
| `media` | Images and audio for posts, events and courses | `MEDIA_BUCKET` |
| `profile-images` | Profile photos | `PROFILE_BUCKET` |

Anyone who has a file's address can open it, so don't store private documents there.

To change the database, follow the [migration rules](operations.md#database-migrations).
