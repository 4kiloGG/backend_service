# 08: Event QR live window

**Priority:** 2

**Blocked by:** 01, 04

**Status:** resolved

**What to build:** Every event has an end and a QR live window, 12 hours before the start until the end by default. The event QR is signed and rotating, scans outside the window are refused, and each student counts once per event.

Spec: `../spec.md`.

- [x] Migration: `qr_opens_at`, `qr_closes_at`; events with no end get `ends_at = starts_at + 3 h` and default windows; unique index (student, event) for event records; idempotent
- [x] Create/update require `ends_at` after `starts_at`; windows default to start − 12 h and the end; opens before closes; closes after the end is refused (`qr_window_after_event_end`)
- [x] Event QR route uses the signed format from 04 and is allowed for admin and qr-moderator
- [x] Scans outside the window get 403 `event_qr_not_live`; a second scan returns the existing record
- [x] Route tests (seam 1) with the patched clock; migration applied twice on the local stack (seam 3)

## Answer

- Migration `supabase/migrations/20261222000000_event_qr_window.sql`: `events.qr_opens_at` and `qr_closes_at`; events with no end (or an end not after the start) get a 3-hour length; default windows filled; a trigger fills the window for inserts that don't set it; `ends_at`, `qr_opens_at`, `qr_closes_at` are NOT NULL with checks `events_ends_after_start`, `events_qr_window_order`, `events_qr_window_within_event`. Repeat event check-ins from before get `attendance.duplicate_of` (the record that counts) and stay as history; the unique index `attendance_once_per_event` covers the rest. Applied twice on the local stack with an event without an end, one ending at its start, and three check-ins by one student.
- One rule for the times (`schemas/event.py`: `event_times_error`, `stored_event_times`). Create requires `ends_at`, fills the window (12 h before the start until the end) and answers 422 `ends_at_before_starts_at`, `qr_window_after_event_end` or `qr_opens_after_closes`. Update checks the stored event merged with the change (review item R4: before, an `ends_at` alone could move before the start); a window still on its default moves with the event, a chosen one must still fit.
- Check-in outside the window: 403 `event_qr_not_live`; a second scan, or a parallel one that loses the unique index, returns the existing record. The event QR was already signed (ticket 04).
- Tests: `tests/events/test_event_times.py` (13), `tests/attendance/test_event_check_in.py` (11), `tests/local_stack/test_event_window_db.py` (5).

For the mobile app: the event form must require an end (create without one is 422 `ends_at`), may offer the QR open and close times, and should show `event_qr_not_live` as "check-in isn't open".
