# 04: Signed, rotating offering QR

**Priority:** 1 (attendance)

**Blocked by:** 02

**Status:** resolved

**What to build:** The offering QR shown by staff changes about every 20 seconds and says when it expires. Students scan it with only the QR text. Copied, old or permanent codes are refused, and course managers can show it too.

Spec: `../spec.md`.

- [x] QR payload format `att1.<kind>.<target id>.<slot>.<signature>`, slot = Unix seconds // 20, HMAC-SHA256 with `ATTENDANCE_QR_SECRET`, truncated and URL-safe
- [x] `ATTENDANCE_QR_SECRET` setting: startup fails in production without it; development has a fixed default; `.env.example` documents it
- [x] Offering QR route returns payload, PNG and `expires_at`; allowed for admin, qr-moderator and course_manager
- [x] Scan accepts the current and the previous slot; an older slot with a valid signature gives `qr_expired`; a bad signature, a wrong format or the old `offering:<id>` / `event:<id>` codes give `qr_invalid`; `course:` codes still give `course_qr_is_for_registration`
- [x] The check-in request needs only `qr_code`; a `student_id` sent by older app builds is ignored
- [x] Time comes from one patchable clock; tests move the clock instead of sleeping
- [x] Route tests (seam 1) for each outcome above; full suite has no new failures

## Answer

`services/attendance_qr.py` issues and verifies the codes (`issue(kind, target_id)` → payload and `expires_at`; `verify(code)` → kind and target, or 400 `qr_invalid` / `qr_expired` / `course_qr_is_for_registration`). The signature is the first 16 bytes of HMAC-SHA256, URL-safe base64 without padding. A code from a future slot is `qr_invalid`. `ATTENDANCE_QR_SECRET` lives in `core/config.py`; production refuses to start without it, development uses a fixed default.

Beyond the ticket:
- **Event QR is signed too.** Refusing the old `event:<id>` codes would otherwise have broken event check-in until ticket 08. Only the signing is done here; the event live window stays with 08, and the event QR route stays admin and qr-moderator.
- **`run:<id>` registration codes** scanned for attendance also answer `course_qr_is_for_registration`.
- **Unknown offering or event is 404 now, not 500.** The target lookup used `.single()`, which raises on zero rows.
- The check-in timestamp comes from `core.clock`.
- Course managers can show the QR for any offering (the role is global; no per-course ownership exists).

Tests: `tests/attendance/test_signed_qr.py`, 26 tests on seam 1 with the clock moved instead of sleeping. The offering's attendance window is stubbed open there, because the check-in rules are ticket 05. Checked on the local stack: live event code 200, old `event:<id>` `qr_invalid`, the same code 41 s later `qr_expired`.

Mobile: the scanner already sends only the QR text (`student_id: ''` is ignored). Staff QR screens must refetch before `expires_at`; today they show one code until closed, which now stops working after 20-40 seconds.
