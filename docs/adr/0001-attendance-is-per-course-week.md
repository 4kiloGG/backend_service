# Course attendance is counted per Course Week

An Offering meets once a week, so we count course attendance as one Attendance Record per Student per Course Week. Every course Attendance Record must name a Course Week. We considered a separate class-sessions table for explicit meetings, but rejected it for now: the schedule (meeting day and time plus the Attendance Window) already defines one meeting a week, and the existing "sessions" are content segments, not meetings. We also rejected keeping per-Offering records, because they can't produce a weekly history.

## Consequences

- Attendance QR codes and manual marking for courses always resolve to one Offering and one Course Week. Scans outside an Attendance Window, or with no Course Week for that meeting, are refused instead of being stored without a week.
- A QR code that names a Course is a Registration QR: scanning it enrolls the Student and never records attendance. Course attendance is only taken through an Offering.
- If an Offering ever needs two meetings a week, this decision has to be reopened.

## Revision (2026-12-20): one record per run-week

A registered student may check in at any Offering of their Course Run, so a Course Week is identified across the run by its week number. Attendance counts once per Student per Course Run per week number: a second check-in that week, at the same or another Offering, returns the existing record. A student's history has one row per held week of each run they are registered in, present or absent.

## Revision (2027-01-02): counting starts when the student does

A held week counts for a student only if its check-in was still open when they registered in the run, so someone who joins in week 8 doesn't start with 7 absences. Events count from the moment the account was created. Anything they did attend always counts as present, whenever it was. The rule lives in `services/attendance_start.py` and applies to the history, the scorecard, the yearly wrap, the run analytics and the attendance report. In the run analytics, each week is measured against the students who had registered by then.
