# Roles and permissions

Two things decide what a person can do: their **role** and their **account status**. The API checks both on every request (`security/authz.py`). Hiding a button in the app is only for convenience.

## Roles

| Role | In the database | For |
| --- | --- | --- |
| Student | `student` | Every member. The default. |
| QR moderator | `qr-moderator` | Takes attendance at classes and events |
| Course manager | `course_manager` | Runs courses: runs, offerings, weeks, quizzes, attendance |
| Admin | `admin` | Everything, including accounts, families, events and reports |

There is no role above admin, by decision. A person has one role. Roles don't include each other, except that admin can do everything.

## What each role can do

✅ yes · — no. "Own" means only their own records.

### Courses

| Action | Student | QR moderator | Course manager | Admin |
| --- | --- | --- | --- | --- |
| See the course list and course details | — | ✅ | ✅ | ✅ |
| See open runs and register in one | ✅ | — | ✅ | ✅ |
| See My Courses | ✅ | — | — | ✅ |
| Open weeks, recordings, resources and quizzes | If registered | — | ✅ | ✅ |
| Create or edit a course | — | — | — | ✅ |
| Create runs; open, close, extend or complete them | — | — | ✅ | ✅ |
| Show a run's registration QR, invite students | — | — | ✅ | ✅ |
| Create offerings, weeks, sessions, chapters, resources, quizzes | — | — | ✅ | ✅ |
| See every student's quiz attempts | — | — | ✅ | ✅ |
| Add a recording | — | — | — | ✅ |
| Enrol or remove students directly | — | — | — | ✅ |
| Set semester dates | — | — | — | ✅ |

### Attendance

| Action | Student | QR moderator | Course manager | Admin |
| --- | --- | --- | --- | --- |
| Check in by scanning | ✅ | ✅ | — | ✅ |
| See own history and scorecard | ✅ | ✅ | ✅ | ✅ |
| Show a class QR | — | ✅ | ✅ | ✅ |
| Mark or undo a class by hand | — | ✅ | ✅ | ✅ |
| Show an event QR, see attendees, mark or undo by hand | — | ✅ | — | ✅ |
| See attendance lists and analytics | — | ✅ | ✅ | ✅ |
| See another student's scorecard | — | — | ✅ | ✅ |

### Community and content

| Action | Student | QR moderator | Course manager | Admin |
| --- | --- | --- | --- | --- |
| Read announcements, events and published blog posts | ✅ | ✅ | ✅ | ✅ |
| Read the forum and the resource library | ✅ | ✅ | ✅ | ✅ |
| Write forum posts, comment, react, edit own | ✅ | ✅ | ✅ | ✅ |
| Lock a forum post | — | — | — | ✅ |
| Write announcements, blog posts, library resources | — | — | — | ✅ |
| Create, edit or delete events and event types | — | — | — | ✅ |

### People and families

| Action | Student | QR moderator | Course manager | Admin |
| --- | --- | --- | --- | --- |
| Edit own profile, link Telegram, notification settings | ✅ | ✅ | ✅ | ✅ |
| Ask to repeat a year; ask to change family | ✅ | ✅ | ✅ | ✅ |
| See families and their members | ✅ | ✅ | ✅ | ✅ |
| See "my family"; ask to leave it | ✅ | — | — | ✅ |
| Answer a leave request | As father or mother | — | — | ✅ |
| Approve or refuse accounts, add students, correct a Batch | — | — | — | ✅ |
| Decide requests; shuffle and assign families | — | — | — | ✅ |
| Graduate or reinstate students | — | — | — | ✅ |
| Broadcasts, reports, dashboard figures | — | — | — | ✅ |

**Without signing in**, anyone can read announcements, events and published blog posts, and use sign-up, login and password reset.

## Account status

| Status | Meaning | Can do |
| --- | --- | --- |
| `pending` | Signed up, waiting for an admin | See and complete their own profile |
| `active` | Approved | Everything their role allows |
| `rejected` | Refused by an admin | See and complete their own profile |
| `disabled` | Switched off | See and complete their own profile |
| `graduated` | Finished the program | Read only; can't register, check in, post or comment |

```mermaid
stateDiagram-v2
  [*] --> pending: signs up
  [*] --> active: added by an admin
  pending --> active: approved
  pending --> rejected: refused
  active --> disabled: in the database
  disabled --> active: in the database
  active --> graduated: program finished
  graduated --> active: reinstated by an admin
```

**Changing a role and disabling an account have no screen and no endpoint yet.** Someone with database access does it with SQL ([how](operations.md#change-a-role-or-disable-an-account)).

A change of status made through the API works at once. A change made in the database can take up to 5 minutes, because the API remembers role and status that long.

## In the code

| Need | Use |
| --- | --- |
| Any active account | `Depends(get_current_user)` |
| Certain roles | `Depends(require_role("admin", "course_manager"))` |
| Open to everyone, but aware of who is signed in | `Depends(get_optional_user)` |

When you add or change a rule:

1. Set it on the route.
2. Test an allowed role and a refused one.
3. Update this page, and the staff guide if staff will notice.
4. Mirror it in the app, in `utils/staff-access.ts` or `utils/attendance-permissions.ts`.
