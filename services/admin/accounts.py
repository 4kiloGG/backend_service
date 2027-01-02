"""Changing a person's role and disabling or enabling their account (Q43).

The rules and the log live in the database function ``change_account``, so a change
and its log entry happen together and an admin always remains.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import HTTPException
from postgrest.exceptions import APIError

from core import clock
from core.metrics import record_event
from core.supabase.client import get_supabase_client
from schemas.admin_account import AccountChange, AccountResponse
from security.authz import invalidate_user_cache

logger = logging.getLogger(__name__)

_CHANGES_SHOWN = 50
_REFUSALS = {
    "insufficient_role": 403,
    "student_not_found": 404,
    "cannot_change_own_account": 409,
    "role_needs_active_account": 409,
    "account_not_approved_yet": 409,
}


def _full_name(row: Dict[str, Any]) -> Optional[str]:
    return f"{row.get('first_name') or ''} {row.get('last_name') or ''}".strip() or None


def get_account(student_id: str, admin_user_id: str) -> AccountResponse:
    sb = get_supabase_client()
    rows = (
        sb.table("students")
        .select("id,user_id,first_name,last_name,email,member_id,batch_year,role,account_verified")
        .eq("id", student_id).limit(1).execute().data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="student_not_found")
    student = rows[0]
    changes = (
        sb.table("account_changes").select("*").eq("student_id", student_id)
        .order("created_at", desc=True).limit(_CHANGES_SHOWN).execute().data or []
    )
    names: Dict[str, Optional[str]] = {}
    if changes:
        admins = sb.table("students").select("user_id,first_name,last_name").in_(
            "user_id", sorted({str(c["changed_by"]) for c in changes})
        ).execute().data or []
        names = {str(a["user_id"]): _full_name(a) for a in admins}
    return AccountResponse(
        student_id=str(student["id"]),
        user_id=str(student["user_id"]),
        full_name=_full_name(student),
        email=student.get("email"),
        member_id=student.get("member_id"),
        batch_year=student.get("batch_year"),
        role=student.get("role"),
        account_status=student["account_verified"],
        is_self=str(student["user_id"]) == str(admin_user_id),
        changes=[AccountChange(**c, changed_by_name=names.get(str(c["changed_by"]))) for c in changes],
    )


def change_account(
    student_id: str,
    admin_user_id: str,
    *,
    role: Optional[str] = None,
    status: Optional[str] = None,
    reason: Optional[str] = None,
) -> AccountResponse:
    """``status`` is "disabled" or "enabled". Asking for what is already so changes nothing."""
    sb = get_supabase_client()
    target = sb.table("students").select("user_id").eq("id", student_id).limit(1).execute().data
    try:
        changed = sb.rpc("change_account", {
            "p_student_id": student_id,
            "p_actor": admin_user_id,
            "p_role": role,
            "p_status": status,
            "p_reason": (reason or "").strip() or None,
            "p_at": clock.now().isoformat(),
        }).execute().data
    except APIError as exc:
        if exc.message in _REFUSALS:
            raise HTTPException(status_code=_REFUSALS[exc.message], detail=exc.message) from exc
        raise
    if changed:
        # Before anything else can fail: until this runs, the person keeps their old access.
        invalidate_user_cache(target[0]["user_id"])
        record_event("admin_account_changed")
        logger.info("admin %s changed account %s: role=%s status=%s", admin_user_id, student_id, role, status)
    return get_account(student_id, admin_user_id)
