# Gibi Gubae

The backend for the Gibi Gubae student fellowship: accounts, courses, attendance, community and family groups.

## Accounts

**Student**:
A person with a profile in the fellowship. Every user of the app is a **Student**, whatever their **Role**.
_Avoid_: User (for the profile), member

**Role**:
What a **Student** is allowed to do: student, course_manager, qr-moderator or admin. Admin is the highest **Role**. The **Student**'s profile is the only source of truth for it.
_Avoid_: Superadmin

**Batch**:
The Ethiopian-calendar year a **Student** joined, e.g. Batch 2016. It identifies them for **Course Runs**, QR codes and reports, and it changes only through an approved **Repeat** or an admin correction.
_Avoid_: Year group, class of, intake

**Year of Study**:
Which year a **Student** is in now: the current E.C. year − their **Batch** + 1. It is always worked out, never entered, so it moves up by itself every Meskerem 1.
_Avoid_: Freshman, sophomore, junior, senior (the old word labels), academic year, year group

**Repeat**:
A **Student** taking a **Year of Study** again. When approved, the student moves to the next **Batch** with a new joined date, and the old **Batch** stays in their history.

**Graduated**:
The **Account Status** a **Student** gets after the last **Year of Study** of their program. It gives read-only access to their own history. It is not the same as disabled.

**Account Status**:
Where a **Student** stands: pending, active, rejected, disabled or **Graduated**. Only an active **Student** can use the app. Pending, rejected and disabled accounts can only view and complete their own profile.
_Avoid_: Verified, approved (as a status name)

## Courses and attendance

**Course**:
A religious teaching program: the reusable template (title, description, chapters) that is given again every year as a new **Course Run**.

**Semester**:
One half of an E.C. year. Most **Course Runs** last one semester; some span both or have their own dates.

**Course Run**:
One edition of a **Course** for one **Batch**, e.g. "Bible basics, Batch 2016" (code BIB101-B2016). A run with no **Batch** is open to everyone and is identified by the E.C. year it is taught. It is open, closed (no new **Registrations**) or completed (final, read-only).
_Avoid_: Edition, instance, cohort (a cohort is an **Offering**)

**Registration**:
A **Student** joining a **Course Run** (an enrollment). It is instant, with no approval and no seat limit, and possible while the run is open.
_Avoid_: Sign-up (for a course), attendance

**Registration QR**:
A QR code that names a **Course Run**. Scanning it creates a **Registration**, never an **Attendance Record**. It doesn't expire, but it only works while that run is open, so last year's code is dead once its run is closed or completed.

**Offering**:
A weekly meeting slot of a **Course Run** (a cohort, e.g. "Saturday"). It meets once a week, on a fixed day and time in a fixed timezone. **Attendance Records** for a course are taken against an **Offering**, never against the **Course** itself.
_Avoid_: Class, section

**Course Week**:
One numbered week of an **Offering**. Its weekly meeting is the **Class Meeting** for that week.
_Avoid_: Module (for the week itself)

**Class Meeting**:
The single weekly meeting of an **Offering**, identified by its **Course Week**. Attendance is counted per **Class Meeting**.
_Avoid_: Session (a session is a content segment inside a **Course Week**, not a meeting)

**Session**:
A segment of course content scheduled inside a **Course Week**. It is not a meeting and attendance is never taken against it.

**Attendance Window**:
The time span around a **Class Meeting** during which a **Student** can check in by QR.

**Attendance Record**:
The fact that one **Student** was present at one **Class Meeting** or one **Event**. There is at most one per **Student** per **Class Meeting** or **Event**.
_Avoid_: Check-in (for the stored fact)

## Events

**Event**:
A one-off spiritual program (a ritual or gathering) on a date and time an admin sets. It is not part of any **Course**.
_Avoid_: Program (alone), session

**QR Live Window**:
The period, set by an admin, during which an **Event**'s attendance QR is accepted. It always ends when the **Event** ends.
