# 24: Library resource fields validated per type

**Priority:** 3 (Swagger)

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** `POST /resources` refuses a song without a media URL and lyrics, and a book with them, with a message naming the field.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [ ] The request schema applies the database rule: a song needs an http(s) or rtsp `media_url` and non-empty `lyrics_text`; other types send neither
- [ ] The refusal is a 422 naming the field, not "A value violates a database rule"
- [ ] Route tests for each case
