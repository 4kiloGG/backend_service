# 24: Library resource fields validated per type

**Priority:** 3 (Swagger)

**Blocked by:** 02

**Status:** resolved

**What to build:** `POST /resources` refuses a song without a media URL and lyrics, and a book with them, with a message naming the field.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [x] The request schema applies the database rule: a song needs an http(s) or rtsp `media_url` and non-empty `lyrics_text`; other types send neither
- [x] The refusal is a 422 naming the field, not "A value violates a database rule"
- [x] Route tests for each case

## Answer

`schemas/resources.song_field_error` states the database rule (`resources_song_fields_required`) as a message naming the field. `ResourceCreate` applies it, so `POST /resources` answers 422 with e.g. "media_url is required for a song". `PUT /resources/{id}` checks the merged values against the stored type when it changes `media_url` or `lyrics_text`, and answers 422 the same way. The response model (`ResourceBase`/`Resource`) is unchanged.

Tests: `tests/resources/test_resource_fields.py` (9). Checked on the local stack: a song without a URL and a book given a URL both get a 422 naming the field; a complete song is created.

Note: the POST refusal uses FastAPI's validation shape (`detail[].msg`), the PUT refusal the app's error envelope, the same split as every other validation error (open question from the API check).
