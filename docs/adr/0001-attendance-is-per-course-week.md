# Course attendance is counted per Course Week

An Offering meets once a week, so we count course attendance as one Attendance Record per Student per Course Week. Every course Attendance Record must name a Course Week. We considered a separate class-sessions table for explicit meetings, but rejected it for now: the schedule (meeting day and time plus the Attendance Window) already defines one meeting a week, and the existing "sessions" are content segments, not meetings. We also rejected keeping per-Offering records, because they can't produce a weekly history.

## Consequences

- Attendance QR codes and manual marking for courses always resolve to one Offering and one Course Week. Scans outside an Attendance Window, or with no Course Week for that meeting, are refused instead of being stored without a week.
- A QR code that names a Course is a Registration QR: scanning it enrolls the Student and never records attendance. Course attendance is only taken through an Offering.
- If an Offering ever needs two meetings a week, this decision has to be reopened.
