"""Per-run batch dispatch & student registration requests (Q29)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Literal, Optional

from fastapi import HTTPException

from core import clock
from core.supabase.client import get_supabase_client
from schemas.course_runs import (
    CourseRegistrationRequestItem,
    CourseRegistrationRequestListResponse,
    CourseRunDispatchRequest,
    CourseRunDispatchResponse,
    RespondRegistrationRequestResponse,
)
from services.course_runs import _auto_complete_if_expired, _get_run, _student_for_user
from services.notifications.channels.telegram import send_telegram_messages
from services.notifications.orchestrator import NotificationRequest, notification_orchestrator
from utils.ethiopian_calendar import ethiopian_year, student_batch_year

logger = logging.getLogger("courses.registration_requests")

REQUEST_COLUMNS = (
    "id,run_id,course_id,student_id,status,invited_by,note,channels_sent,"
    "responded_at,created_at,updated_at"
)


def _full_name(student: Optional[Dict[str, Any]]) -> Optional[str]:
    if not student:
        return None
    full = f"{(student.get('first_name') or '').strip()} {(student.get('last_name') or '').strip()}".strip()
    return full or None


def _run_label(run: Dict[str, Any]) -> str:
    batch = run.get("batch_year")
    if batch is not None:
        return f"Batch {batch}, {run['ec_year']} E.C."
    return f"{run['ec_year']} E.C."


def _resolve_target_students(
    sb,
    run: Dict[str, Any],
    payload: CourseRunDispatchRequest,
) -> tuple[List[Dict[str, Any]], int]:
    current_ec = ethiopian_year(clock.now().date())
    run_batch = run.get("batch_year")
    skipped = 0

    if payload.mode == "request_students":
        requested_ids = list(dict.fromkeys(payload.student_ids or []))
        if not requested_ids:
            raise HTTPException(status_code=400, detail="student_ids_required")
        found: Dict[str, Dict[str, Any]] = {}
        for start in range(0, len(requested_ids), 100):
            chunk = requested_ids[start : start + 100]
            rows = (
                sb.table("students")
                .select("id,user_id,first_name,last_name,member_id,batch_year,academic_year,role,account_verified,telegram_username,telegram_chat_id")
                .in_("id", chunk)
                .execute()
                .data
                or []
            )
            for row in rows:
                found[str(row["id"])] = row
        targets: List[Dict[str, Any]] = []
        for sid in requested_ids:
            stu = found.get(str(sid))
            if not stu or stu.get("account_verified") != "active":
                skipped += 1
                continue
            if run_batch is not None and student_batch_year(stu, current_ec) != run_batch:
                skipped += 1
                continue
            targets.append(stu)
        return targets, skipped

    rows = (
        sb.table("students")
        .select("id,user_id,first_name,last_name,member_id,batch_year,academic_year,role,account_verified,telegram_username,telegram_chat_id")
        .eq("role", "student")
        .eq("account_verified", "active")
        .execute()
        .data
        or []
    )
    if run_batch is None:
        return rows, 0
    targets = [s for s in rows if student_batch_year(s, current_ec) == run_batch]
    return targets, 0


def dispatch_run_registration(
    run_id: str,
    admin_user_id: str,
    payload: CourseRunDispatchRequest,
) -> CourseRunDispatchResponse:
    sb = get_supabase_client()
    run = _auto_complete_if_expired(sb, _get_run(sb, run_id))
    if run.get("status") != "open":
        raise HTTPException(status_code=409, detail="run_not_open")

    course_rows = sb.table("courses").select("id,title").eq("id", run["course_id"]).limit(1).execute().data or []
    course_title = course_rows[0].get("title") if course_rows else "Course"

    targets, skipped_count = _resolve_target_students(sb, run, payload)

    existing_enrollments = (
        sb.table("course_enrollments")
        .select("student_id")
        .eq("run_id", run_id)
        .execute()
        .data
        or []
    )
    enrolled_ids = {str(e["student_id"]) for e in existing_enrollments if e.get("student_id")}

    already_enrolled_count = 0
    to_process: List[Dict[str, Any]] = []
    for stu in targets:
        if str(stu["id"]) in enrolled_ids:
            already_enrolled_count += 1
        else:
            to_process.append(stu)

    now_iso = clock.now().isoformat()

    if payload.mode == "auto_register_batch":
        if to_process:
            rows = [
                {
                    "run_id": run_id,
                    "course_id": run["course_id"],
                    "student_id": stu["id"],
                    "enrolled_at": now_iso,
                }
                for stu in to_process
            ]
            sb.table("course_enrollments").insert(rows).execute()
        return CourseRunDispatchResponse(
            run_id=run_id,
            mode=payload.mode,
            enrolled_count=len(to_process),
            already_enrolled_count=already_enrolled_count,
            skipped_count=skipped_count,
        )

    # request_batch or request_students
    existing_pending = (
        sb.table("course_registration_requests")
        .select("student_id")
        .eq("run_id", run_id)
        .eq("status", "pending")
        .execute()
        .data
        or []
    )
    pending_ids = {str(r["student_id"]) for r in existing_pending if r.get("student_id")}

    already_invited_count = 0
    invited: List[Dict[str, Any]] = []
    for stu in to_process:
        if str(stu["id"]) in pending_ids:
            already_invited_count += 1
        else:
            invited.append(stu)

    note = payload.note.strip() if payload.note and payload.note.strip() else None
    channels = list(dict.fromkeys(payload.channels))

    if invited:
        req_rows = [
            {
                "run_id": run_id,
                "course_id": run["course_id"],
                "student_id": stu["id"],
                "status": "pending",
                "invited_by": admin_user_id,
                "note": note,
                "channels_sent": channels,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            for stu in invited
        ]
        sb.table("course_registration_requests").insert(req_rows).execute()

    channel_summary: Dict[str, Any] = {}
    if invited:
        label = _run_label(run)
        std_channels = [ch for ch in channels if ch in ("in_app", "push", "email")]
        user_ids = [str(s["user_id"]) for s in invited if s.get("user_id")]
        if std_channels and user_ids:
            try:
                summary = notification_orchestrator.deliver(
                    NotificationRequest(
                        recipients=user_ids,
                        template_key="course_registration_request",
                        template_vars={
                            "course_title": course_title,
                            "run_label": label,
                        },
                        channels=std_channels,
                        priority="high",
                        trace_id=run_id,
                    )
                )
                channel_summary["orchestrator"] = {
                    "status": summary.overall_status,
                    "channels": std_channels,
                    "recipient_count": len(user_ids),
                }
            except Exception as exc:
                logger.warning("registration request notification dispatch failed: %s", exc)
                channel_summary["orchestrator"] = {"status": "error", "error": str(exc)}

        if "telegram" in channels:
            tg_text = (
                f"Course Registration Request: {course_title} ({label})."
                + (f"\nNote: {note}" if note else "")
                + "\nOpen the Gibi Gubae app to accept or decline."
            )
            tg_results = send_telegram_messages(invited, tg_text)
            channel_summary["telegram"] = {
                "sent": sum(1 for r in tg_results.values() if r.get("success")),
                "skipped": sum(1 for r in tg_results.values() if r.get("skipped")),
                "failed": sum(1 for r in tg_results.values() if not r.get("success") and not r.get("skipped")),
            }

    return CourseRunDispatchResponse(
        run_id=run_id,
        mode=payload.mode,
        invited_count=len(invited),
        already_enrolled_count=already_enrolled_count,
        already_invited_count=already_invited_count,
        skipped_count=skipped_count,
        channel_summary=channel_summary,
    )


def _enrich_requests(sb, rows: List[Dict[str, Any]]) -> List[CourseRegistrationRequestItem]:
    if not rows:
        return []
    student_ids = list({str(r["student_id"]) for r in rows if r.get("student_id")})
    run_ids = list({str(r["run_id"]) for r in rows if r.get("run_id")})
    course_ids = list({str(r["course_id"]) for r in rows if r.get("course_id")})

    students: Dict[str, Dict[str, Any]] = {}
    for start in range(0, len(student_ids), 100):
        chunk = student_ids[start : start + 100]
        for s in sb.table("students").select("id,member_id,first_name,last_name").in_("id", chunk).execute().data or []:
            students[str(s["id"])] = s

    runs: Dict[str, Dict[str, Any]] = {}
    if run_ids:
        for r in sb.table("course_runs").select("id,ec_year,batch_year").in_("id", run_ids).execute().data or []:
            runs[str(r["id"])] = r

    courses: Dict[str, Dict[str, Any]] = {}
    if course_ids:
        for c in sb.table("courses").select("id,title").in_("id", course_ids).execute().data or []:
            courses[str(c["id"])] = c

    items: List[CourseRegistrationRequestItem] = []
    for row in rows:
        stu = students.get(str(row.get("student_id")))
        run = runs.get(str(row.get("run_id"))) or {}
        course = courses.get(str(row.get("course_id"))) or {}
        items.append(
            CourseRegistrationRequestItem(
                id=str(row["id"]),
                run_id=str(row["run_id"]),
                course_id=str(row["course_id"]),
                course_title=course.get("title"),
                ec_year=run.get("ec_year"),
                batch_year=run.get("batch_year"),
                student_id=str(row["student_id"]),
                member_id=stu.get("member_id") if stu else None,
                student_name=_full_name(stu),
                status=row["status"],
                note=row.get("note"),
                channels_sent=list(row.get("channels_sent") or []),
                responded_at=row.get("responded_at"),
                created_at=row.get("created_at"),
            )
        )
    return items


def list_run_registration_requests(
    run_id: str,
    status: Optional[str] = None,
) -> CourseRegistrationRequestListResponse:
    sb = get_supabase_client()
    _get_run(sb, run_id)
    query = sb.table("course_registration_requests").select(REQUEST_COLUMNS).eq("run_id", run_id)
    if status:
        query = query.eq("status", status)
    rows = query.order("created_at", desc=True).execute().data or []
    return CourseRegistrationRequestListResponse(items=_enrich_requests(sb, rows))


def list_my_registration_requests(
    user_id: str,
    status: Optional[str] = None,
) -> CourseRegistrationRequestListResponse:
    sb = get_supabase_client()
    student = _student_for_user(sb, user_id)
    query = sb.table("course_registration_requests").select(REQUEST_COLUMNS).eq("student_id", student["id"])
    if status:
        query = query.eq("status", status)
    rows = query.order("created_at", desc=True).execute().data or []
    return CourseRegistrationRequestListResponse(items=_enrich_requests(sb, rows))


def respond_to_registration_request(
    user_id: str,
    request_id: str,
    decision: Literal["accept", "decline"],
) -> RespondRegistrationRequestResponse:
    sb = get_supabase_client()
    student = _student_for_user(sb, user_id)
    if student.get("account_verified") == "graduated":
        raise HTTPException(status_code=403, detail="account_graduated")

    rows = (
        sb.table("course_registration_requests")
        .select(REQUEST_COLUMNS)
        .eq("id", request_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="registration_request_not_found")
    req = rows[0]
    if str(req["student_id"]) != str(student["id"]):
        raise HTTPException(status_code=403, detail="forbidden")
    if req.get("status") != "pending":
        raise HTTPException(status_code=409, detail="request_already_responded")

    now_iso = clock.now().isoformat()
    if decision == "decline":
        updated_rows = (
            sb.table("course_registration_requests")
            .update({"status": "declined", "responded_at": now_iso, "updated_at": now_iso})
            .eq("id", request_id)
            .execute()
            .data
            or []
        )
        updated = updated_rows[0] if updated_rows else {**req, "status": "declined", "responded_at": now_iso}
        return RespondRegistrationRequestResponse(
            request=_enrich_requests(sb, [updated])[0],
            enrolled=False,
        )

    run = _auto_complete_if_expired(sb, _get_run(sb, req["run_id"]))
    if run.get("status") != "open":
        raise HTTPException(status_code=403, detail="registration_closed")

    existing_enrollment = (
        sb.table("course_enrollments")
        .select("id")
        .eq("run_id", req["run_id"])
        .eq("student_id", student["id"])
        .limit(1)
        .execute()
        .data
        or []
    )
    if not existing_enrollment:
        sb.table("course_enrollments").insert(
            {
                "run_id": req["run_id"],
                "course_id": req["course_id"],
                "student_id": student["id"],
                "enrolled_at": now_iso,
            }
        ).execute()

    updated_rows = (
        sb.table("course_registration_requests")
        .update({"status": "accepted", "responded_at": now_iso, "updated_at": now_iso})
        .eq("id", request_id)
        .execute()
        .data
        or []
    )
    updated = updated_rows[0] if updated_rows else {**req, "status": "accepted", "responded_at": now_iso}
    return RespondRegistrationRequestResponse(
        request=_enrich_requests(sb, [updated])[0],
        enrolled=True,
    )
