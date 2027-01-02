"""Permanent Member ID helpers (Q31: `GG-<joining batch>-<number>`).

Member IDs are issued once when a student is active/graduated with a batch year,
and are never changed (repeaters keep their original joining-batch Member ID).
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException
from core.supabase.paging import read_all_in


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


def _allocate_next_member_id(sb: Any, batch_year: int) -> str:
    resp = sb.rpc("next_member_id", {"p_batch_year": int(batch_year)}).execute()
    data = getattr(resp, "data", None)
    if isinstance(data, list) and data:
        data = data[0]
    if isinstance(data, str) and data.strip():
        return data.strip()
    raise RuntimeError(f"next_member_id returned no ID for batch {batch_year}")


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


def student_ids_from_member_ids(sb, ids: list[str]) -> list[str]:
    """Staff only ever see GG-... member IDs, so those are accepted next to the database ids."""
    wanted = {sid: sid.strip().upper() for sid in ids if sid.strip().upper().startswith("GG-")}
    if not wanted:
        return ids
    rows = read_all_in(
        lambda: sb.table("students").select("id,member_id"),
        "member_id",
        list(wanted.values()),
    )
    by_member_id = {row["member_id"]: row["id"] for row in rows}
    unknown = [member_id for member_id in dict.fromkeys(wanted.values()) if member_id not in by_member_id]
    if unknown:
        raise HTTPException(status_code=404, detail=f"No student with the ID {', '.join(unknown)}")
    return [by_member_id[wanted[sid]] if sid in wanted else sid for sid in ids]
