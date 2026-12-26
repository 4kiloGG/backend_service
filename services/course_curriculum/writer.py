from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from fastapi import HTTPException

from core.supabase.client import get_supabase_client
from services.course_runs import resolve_run_for_course
from schemas.course_curriculum import (
    ChapterCreateRequest,
    ChapterSessionCreateRequest,
    CourseChapterSessionSummary,
    CourseChapterSummary,
    CourseOfferingCreateRequest,
    CourseOfferingDetail,
    CourseOfferingUpdateRequest,
    CourseWeekCreateRequest,
    CourseWeekDetail,
    CourseWeekPublishRequest,
    ChapterSessionUpdateRequest,
    SessionBlock,
    SessionBlockCreateRequest,
    SessionBlockUpdateRequest,
    SessionResource,
    SessionResourceCreateRequest,
    SessionResourceUpdateRequest,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


_SESSION_COLUMNS = (
    "id,chapter_id,week_id,sequence_in_week,continuation_of,session_title,session_overview,is_final_segment,created_at"
)

_BLOCK_COLUMNS = (
    "id,session_id,block_type,heading,content,sequence,created_at"
)

_RESOURCE_COLUMNS = (
    "id,block_id,resource_type,title,description,url,storage_path,metadata,created_at"
)


def _get_session_row(sb, session_id: str) -> Dict[str, Any]:
    resp = (
        sb.table("course_chapter_sessions")
        .select(_SESSION_COLUMNS)
        .eq("id", session_id)
        .single()
        .execute()
    )
    data = resp.data
    if not data:
        raise HTTPException(status_code=404, detail="course_session_not_found")
    if data.get("is_final_segment") is None:
        data["is_final_segment"] = False
    return dict(data)


def _get_block_with_resources(sb, block_id: str) -> Tuple[Dict[str, Any], List[SessionResource]]:
    resp = (
        sb.table("course_session_blocks")
        .select(_BLOCK_COLUMNS)
        .eq("id", block_id)
        .single()
        .execute()
    )
    data = resp.data
    if not data:
        raise HTTPException(status_code=404, detail="session_block_not_found")
    block = dict(data)
    if block.get("content") is None:
        block["content"] = {}
    resources_resp = (
        sb.table("course_session_resources")
        .select(_RESOURCE_COLUMNS)
        .eq("block_id", block_id)
        .order("created_at")
        .execute()
    )
    resources = [SessionResource(**row) for row in resources_resp.data or []]
    return block, resources


def _get_resource_row(sb, resource_id: str) -> Dict[str, Any]:
    resp = (
        sb.table("course_session_resources")
        .select(_RESOURCE_COLUMNS)
        .eq("id", resource_id)
        .single()
        .execute()
    )
    data = resp.data
    if not data:
        raise HTTPException(status_code=404, detail="session_resource_not_found")
    resource = dict(data)
    if resource.get("metadata") is None:
        resource["metadata"] = {}
    return resource


def create_offering(course_id: str, payload: CourseOfferingCreateRequest) -> CourseOfferingDetail:
    sb = get_supabase_client()
    run = resolve_run_for_course(sb, course_id, payload.run_id)
    insert_data = {
        "course_id": course_id,
        "run_id": run["id"],
        "label": payload.label,
        "cohort": payload.cohort,
        "meeting_day": payload.meeting_day,
        "meeting_time": payload.meeting_time.isoformat(),
        "timezone": payload.timezone,
        "attendance_window_minutes": payload.attendance_window_minutes,
        "release_offset_minutes": payload.release_offset_minutes,
        "updated_at": _now().isoformat(),
    }
    resp = sb.table("course_offerings").insert(insert_data).execute()
    if not resp.data:
        raise HTTPException(status_code=500, detail="create_offering_failed")
    row = resp.data[0] if isinstance(resp.data, list) else resp.data
    return CourseOfferingDetail(**row)


def update_offering(offering_id: str, payload: CourseOfferingUpdateRequest) -> CourseOfferingDetail:
    sb = get_supabase_client()
    update_data = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    if "meeting_time" in update_data:
        update_data["meeting_time"] = update_data["meeting_time"].isoformat()
    update_data["updated_at"] = _now().isoformat()
    if not update_data:
        resp = sb.table("course_offerings").select("*").eq("id", offering_id).single().execute()
        data = resp.data
    else:
        resp = sb.table("course_offerings").update(update_data).eq("id", offering_id).execute()
        data = resp.data[0] if isinstance(resp.data, list) and resp.data else resp.data
    if not data:
        raise HTTPException(status_code=404, detail="course_offering_not_found")
    return CourseOfferingDetail(**data)


def create_week(offering_id: str, payload: CourseWeekCreateRequest) -> CourseWeekDetail:
    sb = get_supabase_client()
    insert_data = {
        "offering_id": offering_id,
        "week_number": payload.week_number,
        "title": payload.title,
        "notes": payload.notes,
    }
    resp = sb.table("course_weeks").insert(insert_data).execute()
    if not resp.data:
        raise HTTPException(status_code=500, detail="create_week_failed")
    row = resp.data[0] if isinstance(resp.data, list) else resp.data
    return CourseWeekDetail(**row)


def toggle_week_publish(week_id: str, payload: CourseWeekPublishRequest) -> CourseWeekDetail:
    sb = get_supabase_client()
    update_data = {
        "is_published": payload.publish,
        "released_at": _now().isoformat() if payload.publish else None,
    }
    resp = sb.table("course_weeks").update(update_data).eq("id", week_id).execute()
    data = resp.data[0] if isinstance(resp.data, list) and resp.data else resp.data
    if not data:
        raise HTTPException(status_code=404, detail="course_week_not_found")
    return CourseWeekDetail(**data)


def create_chapter(course_id: str, payload: ChapterCreateRequest) -> CourseChapterSummary:
    sb = get_supabase_client()
    insert_data = {
        "course_id": course_id,
        "sequence": payload.sequence,
        "title": payload.title,
        "description": payload.description,
        "learning_objectives": payload.learning_objectives,
    }
    resp = sb.table("course_chapters").insert(insert_data).execute()
    if not resp.data:
        raise HTTPException(status_code=500, detail="create_chapter_failed")
    row = resp.data[0] if isinstance(resp.data, list) else resp.data
    return CourseChapterSummary(**row)


def list_chapters(course_id: str) -> list[CourseChapterSummary]:
    sb = get_supabase_client()
    resp = (
        sb.table("course_chapters")
        .select("id,course_id,sequence,title,description,learning_objectives,created_at")
        .eq("course_id", course_id)
        .order("sequence")
        .execute()
    )
    rows = resp.data or []
    return [CourseChapterSummary(**row) for row in rows]


def create_chapter_session(payload: ChapterSessionCreateRequest) -> CourseChapterSessionSummary:
    sb = get_supabase_client()
    if not payload.week_id:
        raise HTTPException(status_code=400, detail="week_id_required")
    insert_data = {
        "chapter_id": payload.chapter_id,
        "week_id": payload.week_id,
        "sequence_in_week": payload.sequence_in_week,
        "continuation_of": payload.continuation_of,
        "session_title": payload.session_title,
        "session_overview": payload.session_overview,
        "is_final_segment": payload.is_final_segment if payload.is_final_segment is not None else False,
    }
    resp = sb.table("course_chapter_sessions").insert(insert_data).execute()
    if not resp.data:
        raise HTTPException(status_code=500, detail="create_chapter_session_failed")
    row = resp.data[0] if isinstance(resp.data, list) else resp.data
    return CourseChapterSessionSummary(**row)


def list_sessions_for_week(week_id: str) -> list[CourseChapterSessionSummary]:
    sb = get_supabase_client()
    resp = (
        sb.table("course_chapter_sessions")
        .select("id,chapter_id,week_id,sequence_in_week,continuation_of,session_title,session_overview,is_final_segment,created_at")
        .eq("week_id", week_id)
        .order("sequence_in_week")
        .execute()
    )
    rows = resp.data or []
    return [CourseChapterSessionSummary(**row) for row in rows]


def create_session_block(session_id: str, payload: SessionBlockCreateRequest) -> SessionBlock:
    sb = get_supabase_client()
    insert_data = {
        "session_id": session_id,
        "block_type": payload.block_type,
        "heading": payload.heading,
        "content": payload.content,
        "sequence": payload.sequence,
    }
    resp = sb.table("course_session_blocks").insert(insert_data).execute()
    if not resp.data:
        raise HTTPException(status_code=500, detail="create_session_block_failed")
    row = resp.data[0] if isinstance(resp.data, list) else resp.data
    if not row:
        raise HTTPException(status_code=500, detail="create_session_block_failed")
    if row.get("content") is None:
        row["content"] = {}
    return SessionBlock(**row, resources=[])


def attach_resource_to_block(block_id: str, payload: SessionResourceCreateRequest) -> SessionResource:
    if not payload.url and not payload.storage_path:
        raise HTTPException(status_code=400, detail="resource_target_required")
    sb = get_supabase_client()
    insert_data = {
        "block_id": block_id,
        "resource_type": payload.resource_type,
        "title": payload.title,
        "description": payload.description,
        "url": payload.url,
        "storage_path": payload.storage_path,
        "metadata": payload.metadata,
    }
    resp = sb.table("course_session_resources").insert(insert_data).execute()
    if not resp.data:
        raise HTTPException(status_code=500, detail="create_resource_failed")
    row = resp.data[0] if isinstance(resp.data, list) else resp.data
    if not row:
        raise HTTPException(status_code=500, detail="create_resource_failed")
    if row.get("metadata") is None:
        row["metadata"] = {}
    return SessionResource(**row)


def update_chapter_session(session_id: str, payload: ChapterSessionUpdateRequest) -> CourseChapterSessionSummary:
    sb = get_supabase_client()
    update_data = payload.model_dump(exclude_unset=True)
    if "is_final_segment" in update_data and update_data["is_final_segment"] is None:
        update_data.pop("is_final_segment")
    if update_data:
        sb.table("course_chapter_sessions").update(update_data).eq("id", session_id).execute()
    row = _get_session_row(sb, session_id)
    return CourseChapterSessionSummary(**row)


def delete_chapter_session(session_id: str) -> None:
    sb = get_supabase_client()
    _get_session_row(sb, session_id)
    sb.table("course_chapter_sessions").delete().eq("id", session_id).execute()


def update_session_block(block_id: str, payload: SessionBlockUpdateRequest) -> SessionBlock:
    sb = get_supabase_client()
    update_data = payload.model_dump(exclude_unset=True)
    if "content" in update_data and update_data["content"] is None:
        update_data["content"] = {}
    if update_data:
        sb.table("course_session_blocks").update(update_data).eq("id", block_id).execute()
    block, resources = _get_block_with_resources(sb, block_id)
    return SessionBlock(**block, resources=resources)


def delete_session_block(block_id: str) -> None:
    sb = get_supabase_client()
    _get_block_with_resources(sb, block_id)
    sb.table("course_session_blocks").delete().eq("id", block_id).execute()


def update_session_resource(resource_id: str, payload: SessionResourceUpdateRequest) -> SessionResource:
    sb = get_supabase_client()
    current = _get_resource_row(sb, resource_id)
    update_data = payload.model_dump(exclude_unset=True)
    if "metadata" in update_data and update_data["metadata"] is None:
        update_data["metadata"] = {}
    proposed = {**current, **update_data}
    if not proposed.get("url") and not proposed.get("storage_path"):
        raise HTTPException(status_code=400, detail="resource_target_required")
    if update_data:
        sb.table("course_session_resources").update(update_data).eq("id", resource_id).execute()
    updated = _get_resource_row(sb, resource_id)
    return SessionResource(**updated)


def delete_session_resource(resource_id: str) -> None:
    sb = get_supabase_client()
    _get_resource_row(sb, resource_id)
    sb.table("course_session_resources").delete().eq("id", resource_id).execute()
