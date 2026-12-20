# 17: Media list survives folders

**Priority:** 2

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** `GET /media/list` lists files and skips folders instead of failing.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [ ] Storage entries with no metadata (folders) are skipped; files report their size
- [ ] Route test (seam 1) with a folder entry and a file entry; checked on the local stack
