# 23: Course resource create documents its block

**Priority:** 3 (Swagger)

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** `POST /courses/{course_id}/resources` documents `block_id` as required, matching what the route needs.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [ ] `block_id` is required in the request schema (422 when missing), and a URL or storage path is required too
- [ ] Swagger shows both rules; the old 400 `block_id_required` path is gone
- [ ] Route test for the missing block and the missing target
