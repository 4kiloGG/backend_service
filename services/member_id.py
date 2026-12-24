"""Permanent Member ID helpers (Q31: `GG-<joining batch>-<number>`).

Member IDs are issued once when a student is active/graduated with a batch year,
and are never changed (repeaters keep their original joining-batch Member ID).
"""

from __future__ import annotations

import re
from typing import Any, Optional

_MEMBER_ID_RE = re.compile(r"^GG-(\d{4})-(\d+)$")


def format_member_id(batch_year: int, sequence: int) -> str:
    return f"GG-{int(batch_year)}-{int(sequence):04d}"


def format_member_identity(
    member_id: Optional[str],
    batch_year: Optional[int],
    year_of_study_val: Optional[int],
) -> Optional[str]:
    parts = []
    if member_id and str(member_id).strip():
        parts.append(str(member_id).strip())
    if batch_year is not None and year_of_study_val is not None:
        parts.append(f"Batch {batch_year} · Year {year_of_study_val}")
    elif batch_year is not None:
        parts.append(f"Batch {batch_year}")
    if not parts:
        return None
    return " · ".join(parts)


def _next_member_id_fallback(sb: Any, batch_year: int) -> str:
    """In-memory sequence fallback for FakeSupabase (which has no `.rpc`)."""
    existing_seq = 0
    try:
        seq_rows = (
            sb.table("member_id_sequences")
            .select("batch_year,last_seq")
            .eq("batch_year", batch_year)
            .limit(1)
            .execute()
            .data
            or []
        )
        if seq_rows:
            existing_seq = max(existing_seq, int(seq_rows[0].get("last_seq") or 0))
    except Exception:
        pass

    prefix = f"GG-{batch_year}-"
    students = sb.table("students").select("member_id").execute().data or []
    for row in students:
        mid = str(row.get("member_id") or "")
        if mid.startswith(prefix):
            m = _MEMBER_ID_RE.match(mid)
            if m and int(m.group(1)) == batch_year:
                existing_seq = max(existing_seq, int(m.group(2)))

    next_seq = existing_seq + 1
    try:
        sb.table("member_id_sequences").upsert(
            {"batch_year": batch_year, "last_seq": next_seq},
            on_conflict="batch_year",
        ).execute()
    except Exception:
        pass
    return format_member_id(batch_year, next_seq)


def _allocate_next_member_id(sb: Any, batch_year: int) -> str:
    if hasattr(sb, "rpc"):
        resp = sb.rpc("next_member_id", {"p_batch_year": int(batch_year)}).execute()
        data = getattr(resp, "data", None)
        if isinstance(data, str) and data.strip():
            return data.strip()
        if isinstance(data, list) and data and isinstance(data[0], str):
            return data[0].strip()
    return _next_member_id_fallback(sb, int(batch_year))


def ensure_member_id(
    sb: Any,
    student_id: str,
    batch_year: Optional[int] = None,
) -> Optional[str]:
    """Issue a permanent Member ID once if eligible; return existing ID unchanged."""
    rows = (
        sb.table("students")
        .select("id,member_id,batch_year,account_verified")
        .eq("id", student_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        return None
    student = rows[0]
    current = student.get("member_id")
    if current and str(current).strip():
        return str(current).strip()

    target_batch = batch_year if batch_year is not None else student.get("batch_year")
    if target_batch is None:
        return None
    if student.get("account_verified") not in ("active", "graduated"):
        return None

    issued = _allocate_next_member_id(sb, int(target_batch))
    sb.table("students").update({"member_id": issued}).eq("id", student_id).execute()
    return issued
