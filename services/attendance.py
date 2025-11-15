from __future__ import annotations

import base64
import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import qrcode
from fastapi import HTTPException

from core.metrics import record_event
from core.supabase.client import get_supabase_client
from schemas.attendance import (
    AttendanceCreateManualRequest,
    AttendanceCreateQRRequest,
    AttendanceQueryResponse,
    AttendanceResponse,
    QRCodeResponse,
)
from services.course_curriculum import get_current_session_window
from services.utils import get_student_id_by_userid


def _parse_qr_payload(payload: str) -> Tuple[str, str]:
    """Return the (kind, id) pair encoded in the QR payload."""
    if not payload or ":" not in payload:
        raise HTTPException(status_code=400, detail="invalid_qr_payload")
    kind, identifier = payload.split(":", 1)
    kind = kind.strip().lower()
    identifier = identifier.strip()
    if kind not in {"course", "event", "offering"} or not identifier:
        raise HTTPException(status_code=400, detail="invalid_qr_payload_kind")
    return kind, identifier


def _ensure_target_exists(kind: str, target_id: str) -> Dict[str, Any]:
    sb = get_supabase_client()
    if kind == "course":
        table, columns = "courses", "id"
    elif kind == "event":
        table, columns = "events", "id"
    elif kind == "offering":
        table, columns = "course_offerings", "id,course_id"
    else:
        raise HTTPException(status_code=400, detail="invalid_target_kind")

    resp = sb.table(table).select(columns).eq("id", target_id).single().execute()
    data = resp.data
    if not data:
        raise HTTPException(status_code=404, detail=f"{kind}_not_found")
    return data


def _find_existing_attendance(
    student_id: str,
    *,
    course_id: Optional[str],
    event_id: Optional[str],
    course_offering_id: Optional[str],
    week_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    sb = get_supabase_client()
    query = sb.table("attendance").select("*").eq("student_id", student_id)
    if course_id:
        query = query.eq("course_id", course_id)
    if event_id:
        query = query.eq("event_id", event_id)
    if course_offering_id:
        query = query.eq("course_offering_id", course_offering_id)
    if week_id:
        query = query.eq("week_id", week_id)
    resp = query.limit(1).execute()
    rows = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    return rows[0] if rows else None


def _parse_timestamp(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        parsed = value.replace("Z", "+00:00")
        return datetime.fromisoformat(parsed)
    return datetime.now(timezone.utc)


def _attendance_response(row: Dict[str, Any], method: str) -> AttendanceResponse:
    return AttendanceResponse(
        id=str(row.get("id")),
        student_id=str(row.get("student_id")),
        course_id=row.get("course_id"),
        course_offering_id=row.get("course_offering_id"),
        event_id=row.get("event_id"),
        week_id=row.get("week_id"),
        timestamp=_parse_timestamp(row.get("timestamp")),
        method=method,  # type: ignore[arg-type]
        recorded_by=row.get("recorded_by"),
    )


def mark_attendance_qr(user_id: str, payload: AttendanceCreateQRRequest) -> AttendanceResponse:
    student_id = get_student_id_by_userid(user_id)
    if not student_id:
        raise HTTPException(status_code=404, detail="student_profile_not_found")

    if getattr(payload, "student_id", None) and payload.student_id != student_id:
        raise HTTPException(status_code=403, detail="student_id_mismatch")

    kind, target_id = _parse_qr_payload(payload.qr_code)
    target_row = _ensure_target_exists(kind, target_id)

    course_id: Optional[str] = None
    event_id: Optional[str] = None
    course_offering_id: Optional[str] = None

    week_id: Optional[str] = None

    if kind == "course":
        course_id = target_id
    elif kind == "event":
        event_id = target_id
    else:
        course_offering_id = target_id
        course_id = target_row.get("course_id")
        window = get_current_session_window(target_id, user_role="student")
        if not window.window_open:
            raise HTTPException(status_code=403, detail="attendance_window_closed")
        # Associate with the target week if provided in the window payload
        try:
            week_obj = getattr(window, "week", None)
            if week_obj and getattr(week_obj, "week", None):
                week_id = week_obj.week.id  # type: ignore[attr-defined]
        except Exception:
            week_id = None

    existing = _find_existing_attendance(
        student_id,
        course_id=course_id,
        event_id=event_id,
        course_offering_id=course_offering_id,
        week_id=week_id,
    )
    if existing:
        record_event("attendance_qr_duplicate")
        return _attendance_response(existing, method="qr")

    now_iso = datetime.now(timezone.utc).isoformat()
    sb = get_supabase_client()
    insert_data = {
        "student_id": student_id,
        "course_id": course_id,
        "event_id": event_id,
        "course_offering_id": course_offering_id,
        "week_id": week_id,
        "timestamp": now_iso,
        "method": "qr",
        "recorded_by": None,
    }
    resp = sb.table("attendance").insert(insert_data).execute()
    row = resp.data[0] if isinstance(resp.data, list) and resp.data else resp.data
    if not row:
        raise HTTPException(status_code=500, detail="attendance_insert_failed")
    record_event("attendance_qr_success")
    return _attendance_response(row, method="qr")


def mark_attendance_manual(user_id: str, payload: AttendanceCreateManualRequest) -> List[AttendanceResponse]:
    course_id = payload.course_id
    event_id = payload.event_id
    course_offering_id = payload.course_offering_id
    week_id = getattr(payload, "week_id", None)
    recorded_by = get_student_id_by_userid(user_id)

    if not any([course_id, event_id, course_offering_id]):
        raise HTTPException(status_code=400, detail="target_required")

    if course_offering_id:
        target_row = _ensure_target_exists("offering", course_offering_id)
        course_id = target_row.get("course_id")
    else:
        kind = "course" if course_id else "event"
        _ensure_target_exists(kind, course_id or event_id or "")

    sb = get_supabase_client()
    responses: List[AttendanceResponse] = []
    now_iso = datetime.now(timezone.utc).isoformat()
    for sid in payload.student_ids:
        existing = _find_existing_attendance(
            sid,
            course_id=course_id,
            event_id=event_id,
            course_offering_id=course_offering_id,
            week_id=week_id,
        )
        if existing:
            responses.append(_attendance_response(existing, method="manual"))
            continue

        insert_data = {
            "student_id": sid,
            "course_id": course_id,
            "event_id": event_id,
            "course_offering_id": course_offering_id,
            "week_id": week_id,
            "timestamp": now_iso,
            "method": "manual",
            "recorded_by": recorded_by,
        }
        resp = sb.table("attendance").insert(insert_data).execute()
        row = resp.data[0] if isinstance(resp.data, list) and resp.data else resp.data
        if row:
            responses.append(_attendance_response(row, method="manual"))

    record_event("attendance_manual_processed")
    return responses


def list_attendance(
    *,
    course_id: Optional[str] = None,
    course_offering_id: Optional[str] = None,
    event_id: Optional[str] = None,
    student_id: Optional[str] = None,
    week_id: Optional[str] = None,
    cursor: Optional[str] = None,
    limit: int = 50,
) -> AttendanceQueryResponse:
    provided = [bool(course_id), bool(course_offering_id), bool(event_id)]
    if provided.count(True) != 1:
        raise HTTPException(status_code=400, detail="provide_exactly_one_of_course_offering_or_event")

    sb = get_supabase_client()
    query = sb.table("attendance").select(
        "id,student_id,course_id,course_offering_id,event_id,timestamp,method,recorded_by"
    )
    if course_id:
        query = query.eq("course_id", course_id)
    if course_offering_id:
        query = query.eq("course_offering_id", course_offering_id)
    if event_id:
        query = query.eq("event_id", event_id)
    if student_id:
        query = query.eq("student_id", student_id)
    if week_id:
        query = query.eq("week_id", week_id)
    if cursor:
        query = query.lt("timestamp", cursor)

    resp = query.order("timestamp", desc=True).limit(limit + 1).execute()
    rows = resp.data or []
    has_more = len(rows) > limit
    if has_more:
        next_cursor = rows[-1]["timestamp"]
        rows = rows[:limit]
    else:
        next_cursor = None

    records = [_attendance_response(row, method=row.get("method", "manual")) for row in rows]
    return AttendanceQueryResponse(records=records, next_cursor=next_cursor, has_more=has_more)


def _generate_qr_image(payload: str) -> str:
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def generate_qr_code_for_course(course_id: str) -> QRCodeResponse:
    _ensure_target_exists("course", course_id)
    payload = f"course:{course_id}"
    image = _generate_qr_image(payload)
    record_event("qr_code_generated_course")
    return QRCodeResponse(
        qr_code=image,
        payload=payload,
        target_type="course",
        target_id=course_id,
    )


def generate_qr_code_for_offering(offering_id: str) -> QRCodeResponse:
    _ensure_target_exists("offering", offering_id)
    payload = f"offering:{offering_id}"
    image = _generate_qr_image(payload)
    record_event("qr_code_generated_offering")
    return QRCodeResponse(
        qr_code=image,
        payload=payload,
        target_type="offering",
        target_id=offering_id,
    )


def generate_qr_code_for_event(event_id: str) -> QRCodeResponse:
    _ensure_target_exists("event", event_id)
    payload = f"event:{event_id}"
    image = _generate_qr_image(payload)
    record_event("qr_code_generated_event")
    return QRCodeResponse(
        qr_code=image,
        payload=payload,
        target_type="event",
        target_id=event_id,
    )
