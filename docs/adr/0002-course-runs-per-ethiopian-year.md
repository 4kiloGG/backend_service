# Registrations and offerings belong to a Course Run, not the Course

The same course is given again every Ethiopian-calendar year to a new batch (often one year group, e.g. 4th-year students), and each batch must have its own registration QR, students, attendance and lifecycle. We added a Course Run (course + E.C. year + optional year group) between the course and its offerings and registrations, instead of copying the course each year (which would duplicate chapters and break history per course) or adding a year column to offerings (which would leave registrations and the QR shared across years).

## Consequences

- A registration QR names a run (`run:<id>`), so last year's code stops working when that run is closed or completed.
- A student registers once per run, not once per course: retaking a course in a later year is a new registration.
- Cohort names are unique within a run, so every year can reuse "Saturday".
- Clients that don't send a `run_id` (older app builds) attach to the course's newest run that isn't completed; one is created for the current E.C. year if none exists.
- Existing data was moved into one 2019 E.C. run per course with no batch (open to everyone).

## Revision (2026-12-20): runs are identified by Batch, not year group

The team decided to identify students by **Batch** (the E.C. year they joined) and to work out the Year of Study from it, because a year group changes every year for the same people and can't tell a repeater from their new batch. A run is therefore course + Batch (open-to-everyone runs, with no batch, are identified by the E.C. year they are taught). Built: `course_runs.batch_year` (null = open to everyone) next to `ec_year` (the year it is taught; a batch can't be later than it). Registration compares the student's batch and refuses others with `wrong_batch`. `students.batch_year` is nullable until Q25 fills it; until then a student's batch is worked out from the year of study in `academic_year`.
