# 08: Event QR live window

**Priority:** 2

**Blocked by:** 01, 04

**Status:** ready-for-agent

**What to build:** Every event has an end and a QR live window, 12 hours before the start until the end by default. The event QR is signed and rotating, scans outside the window are refused, and each student counts once per event.

Spec: `../spec.md`.

- [ ] Migration: `qr_opens_at`, `qr_closes_at`; events with no end get `ends_at = starts_at + 3 h` and default windows; unique index (student, event) for event records; idempotent
- [ ] Create/update require `ends_at` after `starts_at`; windows default to start − 12 h and the end; opens before closes; closes after the end is refused (`qr_window_after_event_end`)
- [ ] Event QR route uses the signed format from 04 and is allowed for admin and qr-moderator
- [ ] Scans outside the window get 403 `event_qr_not_live`; a second scan returns the existing record
- [ ] Route tests (seam 1) with the patched clock; migration applied twice on the local stack (seam 3)
