# 17: Media list survives folders

**Priority:** 2

**Blocked by:** 02

**Status:** resolved

**What to build:** `GET /media/list` lists files and skips folders instead of failing.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [x] Storage entries with no metadata (folders) are skipped; files report their size
- [x] Route test (seam 1) with a folder entry and a file entry; checked on the local stack

## Answer

The route listed the bucket root with a name search, which in Supabase Storage returns only folders (no id, `metadata: null`): it crashed on `.get` of the null metadata, and even without the crash it could never return a file. It now walks `<entity>s/` and each entity id folder (or just `<entity>s/<entity_id>/`), skips folders, and reports each file's path, URL, MIME type and size, paged by path.

Tests: `tests/media/test_media_list.py` (4). Checked on the local stack: the image uploaded in the ticket 16 check is listed with `image/png` and its size.
