# 09: Event attendees, attended flag and past events

**Priority:** 3

**Blocked by:** 08

**Status:** ready-for-agent

**What to build:** Staff see who attended an event, students see whether they attended each event, and anyone can page through past events.

Spec: `../spec.md`.

- [ ] `GET /events/{id}/attendees` (admin, qr-moderator): name, batch if known, time, method
- [ ] Event responses include `attended` for the calling student
- [ ] `GET /events?when=past|upcoming` with the shared keyset cursor; past is newest first; `/events/upcoming` keeps working
- [ ] Route tests (seam 1)
