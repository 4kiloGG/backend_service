from __future__ import annotations
from typing import Optional, List, Tuple, Dict, Any
from datetime import datetime
from fastapi import HTTPException
import qrcode
import io
import base64

from core.supabase.client import get_supabase_client
from schemas.attendance import (
    AttendanceCreateQRRequest,
    AttendanceCreateManualRequest,
    AttendanceResponse,
    AttendanceQueryResponse,
    QRCodeResponse,
)
from services.utils import get_student_id_by_userid
from core.metrics import record_event


def _parse_qr_payload(payload: str) -> Tuple[str, str]:
    """Parse a minimal QR payload of the form 'course:<id>' or 'event:<id>'.
    Returns tuple(kind, id). Raises HTTPException on invalid input.
    """
    if not payload or ":" not in payload:
        raise HTTPException(status_code=400, detail="invalid_qr_payload")
    kind, id_ = payload.split(":", 1)
    kind = kind.strip().lower()
    id_ = id_.strip()
    if kind not in ("course", "event") or not id_:
        raise HTTPException(status_code=400, detail="invalid_qr_payload_kind")
    return kind, id_


def _ensure_target_exists(kind: str, id_: str) -> None:
    sb = get_supabase_client()
    table = "courses" if kind == "course" else "events"
    resp = sb.table(table).select("id").eq("id", id_).single().execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail=f"{kind}_not_found")


def _find_existing_attendance(student_id: str, course_id: Optional[str], event_id: Optional[str]) -> Optional[Dict[str, Any]]:
    sb = get_supabase_client()
    q = sb.table("attendance").select("*")
    q = q.eq("student_id", student_id)
    if course_id:
        q = q.eq("course_id", course_id)
    if event_id:
        q = q.eq("event_id", event_id)
    resp = q.limit(1).execute()
    rows = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    return rows[0] if rows else None


def mark_attendance_qr(user_id: str, payload: AttendanceCreateQRRequest) -> AttendanceResponse:
    student_id = get_student_id_by_userid(user_id)
    if not student_id:
        raise HTTPException(status_code=404, detail="student_profile_not_found")

    # Optional safety: if client provided student_id, ensure it matches resolved student_id
    if getattr(payload, "student_id", None) and payload.student_id != student_id:
        raise HTTPException(status_code=403, detail="student_id_mismatch")

    kind, target_id = _parse_qr_payload(payload.qr_code)
    _ensure_target_exists(kind, target_id)

    course_id = target_id if kind == "course" else None
    event_id = target_id if kind == "event" else None

    existing = _find_existing_attendance(student_id, course_id, event_id)
    if existing:
        record_event("attendance_qr_duplicate")
        return AttendanceResponse(
            id=str(existing.get("id")),
            student_id=str(existing.get("student_id")),
            course_id=existing.get("course_id"),
            event_id=existing.get("event_id"),
            timestamp=datetime.fromisoformat(existing.get("timestamp")) if isinstance(existing.get("timestamp"), str) else existing.get("timestamp"),
            method="qr",
            recorded_by=existing.get("recorded_by"),
        )

    sb = get_supabase_client()
    insert_data = {
        "student_id": student_id,
        "course_id": course_id,
        "event_id": event_id,
        "timestamp": datetime.utcnow().isoformat(),
        "method": "qr",
        "recorded_by": None,
    }
    resp = sb.table("attendance").insert(insert_data).execute()
    row = resp.data[0] if isinstance(resp.data, list) and resp.data else resp.data
    if not row:
        raise HTTPException(status_code=500, detail="attendance_insert_failed")
    record_event("attendance_qr_success")
    return AttendanceResponse(
        id=str(row.get("id")),
        student_id=str(row.get("student_id")),
        course_id=row.get("course_id"),
        event_id=row.get("event_id"),
        timestamp=datetime.fromisoformat(row.get("timestamp")) if isinstance(row.get("timestamp"), str) else row.get("timestamp"),
        method="qr",
        recorded_by=row.get("recorded_by"),
    )


def mark_attendance_manual(user_id: str, payload: AttendanceCreateManualRequest) -> List[AttendanceResponse]:
    # user_id is recorder (moderator/admin)
    course_id = payload.course_id
    event_id = payload.event_id
    if not course_id and not event_id:
        raise HTTPException(status_code=400, detail="target_required")

    kind = "course" if course_id else "event"
    _ensure_target_exists(kind, course_id or event_id or "")

    sb = get_supabase_client()
    out: List[AttendanceResponse] = []
    now_iso = datetime.utcnow().isoformat()
    for sid in payload.student_ids:
        existing = _find_existing_attendance(sid, course_id, event_id)
        if existing:
            out.append(AttendanceResponse(
                id=str(existing.get("id")),
                student_id=str(existing.get("student_id")),
                course_id=existing.get("course_id"),
                event_id=existing.get("event_id"),
                timestamp=datetime.fromisoformat(existing.get("timestamp")) if isinstance(existing.get("timestamp"), str) else existing.get("timestamp"),
                method="manual",
                recorded_by=existing.get("recorded_by"),
            ))
            continue
        insert_data = {
            "student_id": sid,
            "course_id": course_id,
            "event_id": event_id,
            "timestamp": now_iso,
            "method": "manual",
            "recorded_by": None,
        }
        resp = sb.table("attendance").insert(insert_data).execute()
        row = resp.data[0] if isinstance(resp.data, list) and resp.data else resp.data
        if not row:
            # Skip failed ones but continue with others
            continue
        out.append(AttendanceResponse(
            id=str(row.get("id")),
            student_id=str(row.get("student_id")),
            course_id=row.get("course_id"),
            event_id=row.get("event_id"),
            timestamp=datetime.fromisoformat(row.get("timestamp")) if isinstance(row.get("timestamp"), str) else row.get("timestamp"),
            method="manual",
            recorded_by=row.get("recorded_by"),
        ))
    record_event("attendance_manual_processed")
    return out


def list_attendance(course_id: Optional[str] = None, event_id: Optional[str] = None, student_id: Optional[str] = None, cursor: Optional[str] = None, limit: int = 50) -> AttendanceQueryResponse:
    if bool(course_id) == bool(event_id):
        raise HTTPException(status_code=400, detail="provide_exactly_one_of_course_or_event")
    sb = get_supabase_client()
    q = sb.table("attendance").select("id,student_id,course_id,event_id,timestamp,method,recorded_by")
    if course_id:
        q = q.eq("course_id", course_id)
    if event_id:
        q = q.eq("event_id", event_id)
    if student_id:
        q = q.eq("student_id", student_id)
    if cursor:
        q = q.lt("timestamp", cursor)
    resp = q.order("timestamp", desc=True).limit(limit + 1).execute()
    rows = resp.data or []
    has_more = len(rows) > limit
    if has_more:
        next_cursor = rows[-1]["timestamp"]
        rows = rows[:limit]
    else:
        next_cursor = None
    records: List[AttendanceResponse] = []
    for r in rows:
        records.append(AttendanceResponse(
            id=str(r.get("id")),
            student_id=str(r.get("student_id")),
            course_id=r.get("course_id"),
            event_id=r.get("event_id"),
            timestamp=datetime.fromisoformat(r.get("timestamp")) if isinstance(r.get("timestamp"), str) else r.get("timestamp"),
            method=r.get("method"),
            recorded_by=r.get("recorded_by"),
        ))
    return AttendanceQueryResponse(records=records, next_cursor=next_cursor, has_more=has_more)


def generate_qr_code_for_course(course_id: str) -> QRCodeResponse:
    """Generate a QR code for course attendance.
    
    Args:
        course_id: The course ID to generate QR code for
        
    Returns:
        QRCodeResponse with base64 encoded PNG image of the QR code
        
    Raises:
        HTTPException: If course not found
    """
    # Verify course exists
    _ensure_target_exists("course", course_id)
    
    # Create QR code payload
    payload = f"course:{course_id}"
    
    # Generate QR code
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    
    # Create image
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Convert to base64
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    img_str = base64.b64encode(buffer.getvalue()).decode()
    
    record_event("qr_code_generated_course")
    return QRCodeResponse(
        qr_code=img_str,
        payload=payload,
        target_type="course",
        target_id=course_id
    )


def generate_qr_code_for_event(event_id: str) -> QRCodeResponse:
    """Generate a QR code for event attendance.
    
    Args:
        event_id: The event ID to generate QR code for
        
    Returns:
        QRCodeResponse with base64 encoded PNG image of the QR code
        
    Raises:
        HTTPException: If event not found
    """
    # Verify event exists
    _ensure_target_exists("event", event_id)
    
    # Create QR code payload
    payload = f"event:{event_id}"
    
    # Generate QR code
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    
    # Create image
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Convert to base64
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    img_str = base64.b64encode(buffer.getvalue()).decode()
    
    record_event("qr_code_generated_event")
    return QRCodeResponse(
        qr_code=img_str,
        payload=payload,
        target_type="event",
        target_id=event_id
    )
