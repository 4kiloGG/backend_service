# 23: Course resource create documents its block

**Priority:** 3 (Swagger)

**Blocked by:** 02

**Status:** resolved

**What to build:** `POST /courses/{course_id}/resources` documents `block_id` as required, matching what the route needs.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [x] `block_id` is required in the request schema (422 when missing), and a URL or storage path is required too
- [x] Swagger shows both rules; the old 400 `block_id_required` path is gone
- [x] Route test for the missing block and the missing target

## Answer

`CreateCourseResourceRequest.block_id` is required and a model validator requires `url` or `storage_path`, so Swagger documents both and a missing field is a 422 naming it. The service's 400 `block_id_required` / `resource_target_required` checks are gone. Only `POST /courses/{course_id}/resources` uses this model; the app creates resources through `POST /courses/blocks/{block_id}/resources`, which is unchanged.

Tests: `tests/courses/test_course_resource_request.py` (3).
