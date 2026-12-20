"""Short-lived signed attendance QR codes.

A code reads ``att1.<kind>.<target id>.<slot>.<signature>``: ``kind`` is ``offering``
or ``event``, ``slot`` is the 20-second time slot (Unix seconds // 20), and the
signature is a truncated, URL-safe HMAC-SHA256 over everything before it, keyed with
``ATTENDANCE_QR_SECRET``. A scan is accepted in the slot the code was made for and
the one after it, so a code works for 20 to 40 seconds.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from datetime import datetime, timezone
from typing import Tuple

from fastapi import HTTPException

from core import clock
from core.config import get_settings

VERSION = "att1"
SLOT_SECONDS = 20
KINDS = ("offering", "event")
# Codes that belong to course-run registration, not attendance.
_REGISTRATION_PREFIXES = ("course:", "run:")


def _slot_at(moment: datetime) -> int:
    return int(moment.timestamp()) // SLOT_SECONDS


def _signature(body: str) -> str:
    key = get_settings().effective_attendance_qr_secret.encode()
    digest = hmac.new(key, body.encode(), hashlib.sha256).digest()[:16]
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def issue(kind: str, target_id: str) -> Tuple[str, datetime]:
    """Return the code for ``kind``/``target_id`` in the current slot, and when that slot ends."""
    if kind not in KINDS:
        raise ValueError(f"unknown QR kind: {kind}")
    slot = _slot_at(clock.now())
    body = f"{VERSION}.{kind}.{target_id}.{slot}"
    expires_at = datetime.fromtimestamp((slot + 1) * SLOT_SECONDS, tz=timezone.utc)
    return f"{body}.{_signature(body)}", expires_at


def verify(code: str) -> Tuple[str, str]:
    """Return ``(kind, target id)`` for a live code; raise 400 with the reason otherwise.

    ``qr_expired``: signed by us, but its slot is over. ``qr_invalid``: anything else.
    ``course_qr_is_for_registration``: a registration code scanned for attendance.
    """
    code = (code or "").strip()
    if code.lower().startswith(_REGISTRATION_PREFIXES):
        raise HTTPException(status_code=400, detail="course_qr_is_for_registration")

    parts = code.split(".")
    if len(parts) != 5 or parts[0] != VERSION or parts[1] not in KINDS or not parts[2] or not parts[3].isdigit():
        raise HTTPException(status_code=400, detail="qr_invalid")
    _, kind, target_id, slot_text, signature = parts
    body = f"{VERSION}.{kind}.{target_id}.{slot_text}"
    if not hmac.compare_digest(signature, _signature(body)):
        raise HTTPException(status_code=400, detail="qr_invalid")

    age = _slot_at(clock.now()) - int(slot_text)
    if age < 0:
        raise HTTPException(status_code=400, detail="qr_invalid")
    if age > 1:
        raise HTTPException(status_code=400, detail="qr_expired")
    return kind, target_id


__all__ = ["SLOT_SECONDS", "issue", "verify"]
