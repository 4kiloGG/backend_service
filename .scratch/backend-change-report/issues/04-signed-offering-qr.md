# 04: Signed, rotating offering QR

**Priority:** 1 (attendance)

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** The offering QR shown by staff changes about every 20 seconds and says when it expires. Students scan it with only the QR text. Copied, old or permanent codes are refused, and course managers can show it too.

Spec: `../spec.md`.

- [ ] QR payload format `att1.<kind>.<target id>.<slot>.<signature>`, slot = Unix seconds // 20, HMAC-SHA256 with `ATTENDANCE_QR_SECRET`, truncated and URL-safe
- [ ] `ATTENDANCE_QR_SECRET` setting: startup fails in production without it; development has a fixed default; `.env.example` documents it
- [ ] Offering QR route returns payload, PNG and `expires_at`; allowed for admin, qr-moderator and course_manager
- [ ] Scan accepts the current and the previous slot; an older slot with a valid signature gives `qr_expired`; a bad signature, a wrong format or the old `offering:<id>` / `event:<id>` codes give `qr_invalid`; `course:` codes still give `course_qr_is_for_registration`
- [ ] The check-in request needs only `qr_code`; a `student_id` sent by older app builds is ignored
- [ ] Time comes from one patchable clock; tests move the clock instead of sleeping
- [ ] Route tests (seam 1) for each outcome above; full suite has no new failures
