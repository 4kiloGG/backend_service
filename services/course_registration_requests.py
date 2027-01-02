"""Per-run batch dispatch & student registration requests (Q29)."""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Literal, Optional

from fastapi import HTTPException

from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all, read_all_in
from schemas.course_runs import (
    CourseRegistrationRequestItem,
    CourseRegistrationRequestListResponse,
    CourseRunDispatchRequest,
    CourseRunDispatchResponse,
    RespondRegistrationRequestResponse,
)
from services.course_runs import _auto_complete_if_expired, _get_run, _student_for_user
from services.member_id import student_ids_from_member_ids
from services.notifications.channels.telegram import send_telegram_messages
from services.notifications.orchestrator import NotificationRequest, notification_orchestrator
from utils.ethiopian_calendar import ethiopian_year, student_batch_year

logger = logging.getLogger("courses.registration_requests")

REQUEST_COLUMNS = (
    "id,run_id,course_id,student_id,status,invited_by,note,channels_sent,"
    "telegram_status,telegram_error,telegram_sent_at,responded_at,created_at,updated_at"
)
TELEGRAM_STATUSES = ("queued", "sent", "failed", "skipped")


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


TARGET_COLUMNS = (
    "id,user_id,first_name,last_name,member_id,batch_year,academic_year,role,account_verified,"
    "telegram_username,telegram_chat_id"
)
INSERT_CHUNK = 500


def _insert_in_chunks(sb, table: str, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    inserted: List[Dict[str, Any]] = []
    for start in range(0, len(rows), INSERT_CHUNK):
        inserted.extend(sb.table(table).insert(rows[start : start + INSERT_CHUNK]).execute().data or [])
    return inserted


def _resolve_target_students(
    sb,
    run: Dict[str, Any],
    payload: CourseRunDispatchRequest,
) -> tuple[List[Dict[str, Any]], int]:
    current_ec = ethiopian_year(clock.now().date())
    run_batch = run.get("batch_year")
    skipped = 0

    if payload.mode == "request_students":
        if not payload.student_ids:
            raise HTTPException(status_code=400, detail="student_ids_required")
        requested_ids = list(dict.fromkeys(student_ids_from_member_ids(sb, payload.student_ids)))
        rows = read_all_in(lambda: sb.table("students").select(TARGET_COLUMNS), "id", requested_ids)
        found = {str(row["id"]): row for row in rows}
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

    rows = read_all(
        lambda: sb.table("students").select(TARGET_COLUMNS).eq("role", "student").eq("account_verified", "active")
    )
    if run_batch is None:
        return rows, 0
    targets = [s for s in rows if student_batch_year(s, current_ec) == run_batch]
    return targets, 0


def dispatch_run_registration(
    run_id: str,
    admin_user_id: str,
    payload: CourseRunDispatchRequest,
    run_later: Optional[Callable[..., None]] = None,
) -> CourseRunDispatchResponse:
    """Enroll or invite a run's students. Telegram messages go through ``run_later``
    (the route passes FastAPI's background tasks), so the admin doesn't wait for them."""
    sb = get_supabase_client()
    run = _auto_complete_if_expired(sb, _get_run(sb, run_id))
    if run.get("status") != "open":
        raise HTTPException(status_code=409, detail="run_not_open")

    course_rows = sb.table("courses").select("id,title").eq("id", run["course_id"]).limit(1).execute().data or []
    course_title = course_rows[0].get("title") if course_rows else "Course"

    targets, skipped_count = _resolve_target_students(sb, run, payload)

    existing_enrollments = read_all(lambda: sb.table("course_enrollments").select("id,student_id").eq("run_id", run_id))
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
            _insert_in_chunks(sb, "course_enrollments", rows)
        return CourseRunDispatchResponse(
            run_id=run_id,
            mode=payload.mode,
            enrolled_count=len(to_process),
            already_enrolled_count=already_enrolled_count,
            skipped_count=skipped_count,
        )

    # request_batch or request_students
    existing_pending = read_all(
        lambda: sb.table("course_registration_requests").select("id,student_id").eq("run_id", run_id).eq("status", "pending")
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
                "telegram_status": "queued" if "telegram" in channels else None,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            for stu in invited
        ]
        inserted_requests = _insert_in_chunks(sb, "course_registration_requests", req_rows)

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
            request_ids = {str(r["student_id"]): str(r["id"]) for r in inserted_requests}
            tg_invites = [{**stu, "request_id": request_ids[str(stu["id"])]} for stu in invited
                          if str(stu["id"]) in request_ids]
            (run_later or _call_now)(send_invitations_by_telegram, tg_invites, tg_text)
            channel_summary["telegram"] = {"queued": len(tg_invites)}

    return CourseRunDispatchResponse(
        run_id=run_id,
        mode=payload.mode,
        invited_count=len(invited),
        already_enrolled_count=already_enrolled_count,
        already_invited_count=already_invited_count,
        skipped_count=skipped_count,
        channel_summary=channel_summary,
    )


def _call_now(fn: Callable[..., None], *args: Any) -> None:
    fn(*args)


def send_invitations_by_telegram(invites: List[Dict[str, Any]], text: str) -> None:
    """Send the invitations by Telegram and save each one's result on its invitation."""
    sb = get_supabase_client()
    request_ids = {str(inv.get("user_id")): inv["request_id"] for inv in invites if inv.get("user_id")}
    try:
        results = send_telegram_messages(invites, text)
    except Exception as exc:
        logger.exception("telegram invitations failed")
        results = {uid: {"success": False, "error": f"delivery_crashed: {exc}"} for uid in request_ids}

    now_iso = clock.now().isoformat()
    groups: Dict[tuple, List[str]] = {}
    for uid, request_id in request_ids.items():
        outcome = results.get(uid) or {"success": False, "error": "no_result"}
        if outcome.get("success"):
            key = ("sent", None)
        elif outcome.get("skipped"):
            key = ("skipped", outcome.get("reason"))
        else:
            key = ("failed", outcome.get("error"))
        groups.setdefault(key, []).append(request_id)
    for (status, error), ids in groups.items():
        values = {"telegram_status": status, "telegram_error": error, "updated_at": now_iso}
        if status == "sent":
            values["telegram_sent_at"] = now_iso
        for start in range(0, len(ids), 100):
            sb.table("course_registration_requests").update(values).in_("id", ids[start : start + 100]).execute()
    sent = len(groups.get(("sent", None), []))
    logger.info("telegram invitations: %s sent of %s", sent, len(request_ids))


def _telegram_counts(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    counts = {status: 0 for status in TELEGRAM_STATUSES}
    for row in rows:
        if row.get("telegram_status") in counts:
            counts[row["telegram_status"]] += 1
    return counts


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
                telegram_status=row.get("telegram_status"),
                telegram_error=row.get("telegram_error"),
                telegram_sent_at=row.get("telegram_sent_at"),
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

    def query():
        q = sb.table("course_registration_requests").select(REQUEST_COLUMNS).eq("run_id", run_id)
        return q.eq("status", status) if status else q

    rows = sorted(read_all(query), key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return CourseRegistrationRequestListResponse(
        items=_enrich_requests(sb, rows), telegram_counts=_telegram_counts(rows)
    )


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
