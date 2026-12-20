# 25: Course managers and QR moderators can find courses and offerings

**Priority:** 2

**Blocked by:** 02

**Status:** resolved

**What to build:** Course managers can list and open courses. QR moderators can list and open courses, and list and open a course's offerings, so they can find the offering whose QR they show.

Found by the API check of 2026-12-20. Decided by the user on 2026-12-20.

- [x] `GET /courses` and `GET /courses/{id}` allow admin, course_manager and qr-moderator (route and service)
- [x] `GET /courses/{id}/offerings` and `GET /courses/offerings/{id}` also allow qr-moderator
- [x] Students are still refused the course list and detail (403)
- [x] Route tests for each role

## Answer

`GET /courses` and `GET /courses/{id}` allow admin, course_manager and qr-moderator, in the route (`COURSE_FINDERS`) and in the service (`COURSE_FINDER_ROLES`). The offering list and offering detail also allow qr-moderator. Students still get 403.

Tests: `tests/courses/test_staff_can_find_courses.py` (7). Checked on the local stack: a moderator lists courses, opens one, lists its offerings, opens an offering and shows its QR.
