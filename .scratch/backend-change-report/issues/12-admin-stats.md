# 12: Admin dashboard figures

**Priority:** 3

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** Admins get the dashboard figures from one call.

Spec: `../spec.md`.

- [ ] `GET /admin/stats` (admin only): `pending_approvals`, `draft_blog_posts`, `events_next_7_days`, `active_students`, `family_leave_requests_waiting`
- [ ] Counts use the database's exact count
- [ ] Route tests (seam 1), including 403 for non-admins
