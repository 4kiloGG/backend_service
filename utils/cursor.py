"""Keyset pagination cursor helpers shared by list endpoints."""
import base64
import uuid
from datetime import datetime
from typing import Tuple

from fastapi import HTTPException

CURSOR_SEPARATOR = "|"


def encode_cursor(timestamp: str, id_: str) -> str:
    raw = f"{timestamp}{CURSOR_SEPARATOR}{id_}".encode()
    return base64.urlsafe_b64encode(raw).decode()


def decode_cursor(cursor: str) -> Tuple[str, str]:
    """Decode and validate a cursor as ``<iso timestamp>|<uuid>``.

    Both halves are spliced into a PostgREST filter, so reject anything that is
    not a real timestamp and UUID rather than passing it through.
    """
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        timestamp, id_ = raw.split(CURSOR_SEPARATOR, 1)
        datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        id_ = str(uuid.UUID(id_))
        return timestamp, id_
    except Exception:
        raise HTTPException(status_code=400, detail="invalid cursor")


def apply_cursor(
    query,
    timestamp_column: str,
    id_column: str,
    timestamp: str,
    id_: str,
    descending: bool = True,
):
    """Restrict ``query`` to rows strictly after the cursor position."""
    op = "lt" if descending else "gt"
    return query.or_(
        f"{timestamp_column}.{op}.{timestamp},"
        f"and({timestamp_column}.eq.{timestamp},{id_column}.{op}.{id_})"
    )
