# 27: Validation errors (422) use the error envelope

**Priority:** 3

**Blocked by:** 02

**Status:** resolved

**What to build:** A 422 from request validation answers in the same envelope as every other error, and Swagger documents that shape.

Found by the API check of 2026-12-20. Decided by the user on 2026-12-20.

- [x] 422 answers `{"error": {"code": "422", "message", "fields": [{field, location, message}]}, "request_id"}`, with no `detail`
- [x] `message` summarises every field problem, so clients that only show `error.message` stay readable
- [x] Swagger's 422 responses reference `ValidationErrorResponse`; FastAPI's `HTTPValidationError` is gone
- [x] Route tests

## Answer

`main.py` handles `RequestValidationError`: each problem becomes `{field, location, message}` (location is body, query, path, header or cookie; pydantic's "Value error, " prefix is dropped), and `message` joins them as `field: message; …`. The OpenAPI schema is patched once to point every 422 at `ValidationErrorResponse` (`schemas/errors.py`). The mobile app reads `error.message` first, so it needs no change; its `detail` parsing becomes unused.

Tests: `tests/test_validation_error_envelope.py` (4). Checked on the local stack: `GET /blog/posts?limit=0` answers the envelope, and `/openapi.json` has no `HTTPValidationError`.
