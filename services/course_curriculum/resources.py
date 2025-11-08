from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

from fastapi import HTTPException

from core.supabase.client import get_supabase_client
from schemas.courses import CourseResource, CreateCourseResourceRequest


def _normalize_metadata(raw: object) -> Dict[str, object]:
    if isinstance(raw, dict):
        return raw
    return {}


def _extract_duration(meta: Dict[str, object]) -> Optional[int]:
    value = meta.get("duration_sec")
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _extract_session_date(meta: Dict[str, object]) -> Optional[date]:
    value = meta.get("session_date")
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


def list_course_resources_for_course(course_id: str) -> List[CourseResource]:
    sb = get_supabase_client()

    offerings_resp = sb.table("course_offerings").select("id").eq("course_id", course_id).execute()
    offering_rows = offerings_resp.data or []
    offering_ids = [row["id"] for row in offering_rows if row.get("id")]
    if not offering_ids:
        return []
    offering_id_set = set(offering_ids)

    weeks_resp = (
        sb.table("course_weeks")
        .select("id,offering_id,week_number")
        .in_("offering_id", offering_ids)
        .execute()
    )
    week_rows = weeks_resp.data or []
    if not week_rows:
        return []
    week_map = {row["id"]: row for row in week_rows if row.get("id")}
    week_ids = list(week_map.keys())
    if not week_ids:
        return []

    sessions_resp = (
        sb.table("course_chapter_sessions")
        .select("id,week_id,sequence_in_week,session_title,chapter_id")
        .in_("week_id", week_ids)
        .execute()
    )
    session_rows = sessions_resp.data or []
    if not session_rows:
        return []
    session_map = {row["id"]: row for row in session_rows if row.get("id")}
    session_ids = list(session_map.keys())
    if not session_ids:
        return []

    blocks_resp = (
        sb.table("course_session_blocks")
        .select("id,session_id")
        .in_("session_id", session_ids)
        .execute()
    )
    block_rows = blocks_resp.data or []
    if not block_rows:
        return []
    block_map = {row["id"]: row for row in block_rows if row.get("id")}
    block_ids = list(block_map.keys())
    if not block_ids:
        return []

    resources_resp = (
        sb.table("course_session_resources")
        .select("id,block_id,resource_type,title,description,url,storage_path,metadata,created_at")
        .in_("block_id", block_ids)
        .order("created_at", desc=True)
        .execute()
    )
    resource_rows = resources_resp.data or []
    if not resource_rows:
        return []

    chapter_ids = [cid for cid in {row.get("chapter_id") for row in session_rows} if cid]
    chapter_titles: Dict[str, str] = {}
    if chapter_ids:
        chapters_resp = (
            sb.table("course_chapters")
            .select("id,title")
            .in_("id", chapter_ids)
            .execute()
        )
        chapter_titles = {
            row["id"]: row.get("title")
            for row in (chapters_resp.data or [])
            if row.get("id")
        }

    items: List[CourseResource] = []
    for row in resource_rows:
        block_id = row.get("block_id")
        block = block_map.get(block_id)
        if not block:
            continue
        session = session_map.get(block.get("session_id"))
        if not session:
            continue
        week = week_map.get(session.get("week_id"))
        if not week:
            continue
        offering_id = week.get("offering_id")
        if not offering_id or offering_id not in offering_id_set:
            continue

        metadata = _normalize_metadata(row.get("metadata"))
        resource = CourseResource(
            id=row.get("id"),
            course_id=course_id,
            offering_id=offering_id,
            session_id=session.get("id"),
            block_id=block_id,
            resource_type=row.get("resource_type"),
            title=row.get("title"),
            description=row.get("description"),
            url=row.get("url"),
            storage_path=row.get("storage_path"),
            cover_image_url=metadata.get("cover_image_url"),
            metadata=metadata,
            session_date=_extract_session_date(metadata),
            duration_sec=_extract_duration(metadata),
            created_at=row.get("created_at"),
            updated_at=None,
            week_number=week.get("week_number"),
            session_sequence_in_week=session.get("sequence_in_week"),
            session_title=session.get("session_title"),
            chapter_title=chapter_titles.get(session.get("chapter_id")),
        )
        items.append(resource)

    return items


def create_course_resource_for_course(course_id: str, payload: CreateCourseResourceRequest) -> CourseResource:
    if not payload.block_id:
        raise HTTPException(status_code=400, detail="block_id_required")
    if not payload.url and not payload.storage_path:
        raise HTTPException(status_code=400, detail="resource_target_required")

    sb = get_supabase_client()

    block_resp = (
        sb.table("course_session_blocks")
        .select("id,session_id")
        .eq("id", payload.block_id)
        .single()
        .execute()
    )
    block = block_resp.data
    if not block:
        raise HTTPException(status_code=404, detail="session_block_not_found")

    session_resp = (
        sb.table("course_chapter_sessions")
        .select("id,week_id")
        .eq("id", block["session_id"])
        .single()
        .execute()
    )
    session = session_resp.data
    if not session:
        raise HTTPException(status_code=404, detail="session_not_found")

    if payload.session_id and payload.session_id != session.get("id"):
        raise HTTPException(status_code=400, detail="session_mismatch")

    week_resp = (
        sb.table("course_weeks")
        .select("id,offering_id")
        .eq("id", session["week_id"])
        .single()
        .execute()
    )
    week = week_resp.data
    if not week:
        raise HTTPException(status_code=404, detail="week_not_found")

    offering_resp = (
        sb.table("course_offerings")
        .select("id,course_id")
        .eq("id", week["offering_id"])
        .single()
        .execute()
    )
    offering = offering_resp.data
    if not offering or offering.get("course_id") != course_id:
        raise HTTPException(status_code=400, detail="block_not_in_course")

    metadata = payload.metadata.copy() if payload.metadata else {}
    if payload.cover_image_url:
        metadata.setdefault("cover_image_url", payload.cover_image_url)
    if payload.duration_sec is not None:
        metadata["duration_sec"] = payload.duration_sec
    if payload.session_date:
        metadata["session_date"] = payload.session_date.isoformat()

    insert_payload = {
        "block_id": payload.block_id,
        "resource_type": payload.resource_type,
        "title": payload.title,
        "description": payload.description,
        "url": payload.url,
        "storage_path": payload.storage_path,
        "metadata": metadata,
    }

    resp = sb.table("course_session_resources").insert(insert_payload).execute()
    row = resp.data[0] if isinstance(resp.data, list) and resp.data else resp.data
    if not row or not row.get("id"):
        raise HTTPException(status_code=500, detail="failed_to_create_resource")

    return get_course_resource_by_id(row["id"])


def get_course_resource_by_id(resource_id: str) -> CourseResource:
    sb = get_supabase_client()

    resource_resp = (
        sb.table("course_session_resources")
        .select("id,block_id,resource_type,title,description,url,storage_path,metadata,created_at")
        .eq("id", resource_id)
        .single()
        .execute()
    )
    resource_row = resource_resp.data
    if not resource_row:
        raise HTTPException(status_code=404, detail="resource_not_found")

    block_resp = (
        sb.table("course_session_blocks")
        .select("id,session_id")
        .eq("id", resource_row.get("block_id"))
        .single()
        .execute()
    )
    block = block_resp.data
    if not block:
        raise HTTPException(status_code=404, detail="resource_block_not_found")

    session_resp = (
        sb.table("course_chapter_sessions")
        .select("id,week_id,sequence_in_week,session_title,chapter_id")
        .eq("id", block.get("session_id"))
        .single()
        .execute()
    )
    session = session_resp.data
    if not session:
        raise HTTPException(status_code=404, detail="resource_session_not_found")

    week_resp = (
        sb.table("course_weeks")
        .select("id,offering_id,week_number")
        .eq("id", session.get("week_id"))
        .single()
        .execute()
    )
    week = week_resp.data
    if not week:
        raise HTTPException(status_code=404, detail="resource_week_not_found")

    offering_resp = (
        sb.table("course_offerings")
        .select("id,course_id")
        .eq("id", week.get("offering_id"))
        .single()
        .execute()
    )
    offering = offering_resp.data
    if not offering:
        raise HTTPException(status_code=404, detail="resource_offering_not_found")

    chapter_title = None
    chapter_id = session.get("chapter_id")
    if chapter_id:
        chapter_resp = (
            sb.table("course_chapters")
            .select("id,title")
            .eq("id", chapter_id)
            .limit(1)
            .execute()
        )
        chapter_data = chapter_resp.data
        if isinstance(chapter_data, list) and chapter_data:
            chapter_title = chapter_data[0].get("title")
        elif isinstance(chapter_data, dict):
            chapter_title = chapter_data.get("title")

    metadata = _normalize_metadata(resource_row.get("metadata"))

    resource = CourseResource(
        id=resource_row.get("id"),
        course_id=offering.get("course_id"),
        offering_id=offering.get("id"),
        session_id=session.get("id"),
        block_id=block.get("id"),
        resource_type=resource_row.get("resource_type"),
        title=resource_row.get("title"),
        description=resource_row.get("description"),
        url=resource_row.get("url"),
        storage_path=resource_row.get("storage_path"),
        cover_image_url=metadata.get("cover_image_url"),
        metadata=metadata,
        session_date=_extract_session_date(metadata),
        duration_sec=_extract_duration(metadata),
        created_at=resource_row.get("created_at"),
        updated_at=None,
        week_number=week.get("week_number"),
        session_sequence_in_week=session.get("sequence_in_week"),
        session_title=session.get("session_title"),
        chapter_title=chapter_title,
    )

    if not resource.course_id:
        raise HTTPException(status_code=404, detail="resource_course_not_found")

    return resource
