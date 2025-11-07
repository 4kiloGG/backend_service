"""One-off helper to migrate legacy course recordings into the new curriculum tables.

Usage (local):
    python scripts\migrate_legacy_courses.py [--dry-run]

The script will:
    * Create a default course offering per course (if none exists)
    * Generate sequential weeks based on existing recording session dates
    * Create a single legacy chapter per course and migrate recordings as sessions
    * Attach resource blocks pointing back to the legacy `course_recordings` rows

It can be re-run safely; existing offerings, weeks and sessions tagged with
`legacy_recording_id` will be skipped.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from datetime import datetime, time, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

# Ensure project root on path when executed directly
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.supabase.client import get_supabase_client  # type: ignore
from schemas.course_curriculum import (
    ChapterCreateRequest,
    ChapterSessionCreateRequest,
    CourseOfferingCreateRequest,
    CourseWeekCreateRequest,
    SessionBlockCreateRequest,
    SessionResourceCreateRequest,
)
from services.course_curriculum import (
    attach_resource_to_block,
    create_chapter,
    create_chapter_session,
    create_offering,
    create_session_block,
    create_week,
    list_chapters,
)

LEGACY_OFFERING_LABEL = "Legacy Offering"
LEGACY_CHAPTER_TITLE = "Legacy Course Content"
LEGACY_BLOCK_HEADING = "Legacy Recording"
DEFAULT_MEETING_TIME = time(hour=9, minute=0)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Migrate legacy course recordings into curriculum tables")
    parser.add_argument("--dry-run", action="store_true", help="Inspect actions without writing changes")
    return parser.parse_args()


def _parse_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except Exception:
            return None


def _parse_session_date(record: Dict[str, Any]) -> Optional[datetime]:
    date_val = record.get("session_date")
    if date_val:
        try:
            return datetime.fromisoformat(str(date_val))
        except Exception:
            pass
    created_at = record.get("created_at")
    return _parse_date(created_at)


def _infer_meeting_day(recordings: Iterable[Dict[str, Any]]) -> str:
    days: Counter[str] = Counter()
    for record in recordings:
        dt = _parse_session_date(record)
        if not dt:
            continue
        day = dt.strftime("%A").lower()
        days.update([day])
    if not days:
        return "monday"
    return days.most_common(1)[0][0]


def _ensure_offering(course: Dict[str, Any], dry_run: bool) -> str:
    sb = get_supabase_client()
    existing = (
        sb.table("course_offerings")
        .select("id")
        .eq("course_id", course["id"])
        .eq("label", LEGACY_OFFERING_LABEL)
        .limit(1)
        .execute()
    )
    if existing.data:
        return existing.data[0]["id"]

    recordings = (
        sb.table("course_recordings")
        .select("session_date,created_at")
        .eq("course_id", course["id"])
        .execute()
        .data
        or []
    )
    meeting_day = _infer_meeting_day(recordings)

    request = CourseOfferingCreateRequest(
        label=LEGACY_OFFERING_LABEL,
        cohort=None,
        meeting_day=meeting_day,  # type: ignore[arg-type]
        meeting_time=DEFAULT_MEETING_TIME,
        timezone="UTC",
        attendance_window_minutes=30,
        release_offset_minutes=0,
    )

    if dry_run:
        print(f"[dry-run] Would create offering for course {course['id']} day={meeting_day}")
        # Return placeholder ID to keep flow consistent
        return "DRY-OFFERING"

    offering = create_offering(course["id"], request)
    print(f"Created offering {offering.id} for course {course['code']}")
    return offering.id


def _ensure_chapter(course_id: str, dry_run: bool) -> str:
    chapters = list_chapters(course_id)
    for chapter in chapters:
        if chapter.title == LEGACY_CHAPTER_TITLE:
            return chapter.id
    request = ChapterCreateRequest(
        sequence=len(chapters) + 1,
        title=LEGACY_CHAPTER_TITLE,
        description="Migrated legacy recordings",
        learning_objectives=None,
    )
    if dry_run:
        print(f"[dry-run] Would create legacy chapter for course {course_id}")
        return "DRY-CHAPTER"
    chapter = create_chapter(course_id, request)
    print(f"Created chapter {chapter.id} for course {course_id}")
    return chapter.id


def _gather_recordings(course_id: str) -> List[Dict[str, Any]]:
    sb = get_supabase_client()
    resp = (
        sb.table("course_recordings")
        .select("id,course_id,title,session_date,audio_url,cover_image_url,duration_sec,created_at")
        .eq("course_id", course_id)
        .order("session_date")
        .order("created_at")
        .execute()
    )
    return resp.data or []


def _build_weeks(recordings: List[Dict[str, Any]]) -> List[Tuple[datetime, List[Dict[str, Any]]]]:
    buckets: Dict[datetime, List[Dict[str, Any]]] = defaultdict(list)
    for record in recordings:
        dt = _parse_session_date(record)
        if not dt:
            dt = datetime.now(timezone.utc)
        key = datetime(dt.year, dt.month, dt.day, tzinfo=timezone.utc)
        buckets[key].append(record)
    ordered = sorted(buckets.items(), key=lambda item: item[0])
    return ordered


def _ensure_week(offering_id: str, week_number: int, week_date: datetime, dry_run: bool) -> str:
    if dry_run:
        print(f"[dry-run] Would create week {week_number} on {week_date.date()} for offering {offering_id}")
        return f"DRY-WEEK-{week_number}"

    sb = get_supabase_client()
    existing = (
        sb.table("course_weeks")
        .select("id")
        .eq("offering_id", offering_id)
        .eq("week_number", week_number)
        .limit(1)
        .execute()
    )
    if existing.data:
        return existing.data[0]["id"]

    request = CourseWeekCreateRequest(
        week_number=week_number,
        title=f"Week {week_number}",
        notes=f"Legacy content for {week_date.date().isoformat()}",
    )
    week = create_week(offering_id, request)
    release_at = week_date if week_date <= datetime.now(timezone.utc) else None
    if release_at:
        get_supabase_client().table("course_weeks").update({
            "is_published": True,
            "released_at": release_at.isoformat(),
        }).eq("id", week.id).execute()
    print(f"Created week {week.week_number} ({week.id}) for offering {offering_id}")
    return week.id


def _session_exists(recording_id: str) -> bool:
    sb = get_supabase_client()
    resp = (
        sb.table("course_session_resources")
        .select("id,metadata")
        .contains("metadata", {"legacy_recording_id": recording_id})
        .execute()
    )
    return bool(resp.data)


def _migrate_recording(
    course_id: str,
    chapter_id: str,
    week_id: str,
    sequence_in_week: int,
    previous_session_id: Optional[str],
    recording: Dict[str, Any],
    dry_run: bool,
) -> Optional[str]:
    if not dry_run and _session_exists(recording["id"]):
        print(f"Skipping recording {recording['id']} (already migrated)")
        return None

    session_req = ChapterSessionCreateRequest(
        chapter_id=chapter_id,
        week_id=week_id,
        sequence_in_week=sequence_in_week,
        continuation_of=previous_session_id,
        session_title=recording.get("title"),
        session_overview=None,
        is_final_segment=False,
    )
    if dry_run:
        print(f"[dry-run] Would create session for recording {recording['id']} in week {week_id}")
        return "DRY-SESSION"

    session = create_chapter_session(session_req)

    block_req = SessionBlockCreateRequest(
        block_type="resource_group",
        heading=LEGACY_BLOCK_HEADING,
        content={
            "legacy_recording_id": recording["id"],
            "source": "course_recordings",
            "created_at": recording.get("created_at"),
        },
        sequence=1,
    )
    block = create_session_block(session.id, block_req)

    resource_req = SessionResourceCreateRequest(
        resource_type="audio",
        title=recording.get("title") or "Legacy Recording",
        description="Migrated from legacy course recordings",
        url=recording.get("audio_url"),
        storage_path=None,
        metadata={
            "legacy_recording_id": recording["id"],
            "cover_image_url": recording.get("cover_image_url"),
            "duration_sec": recording.get("duration_sec"),
            "migrated_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    attach_resource_to_block(block.id, resource_req)
    print(f"Migrated recording {recording['id']} into session {session.id}")
    return session.id


def migrate_course(course: Dict[str, Any], dry_run: bool) -> None:
    recordings = _gather_recordings(course["id"])
    if not recordings:
        print(f"No recordings found for course {course['code']}, skipping")
        return

    offering_id = _ensure_offering(course, dry_run)
    chapter_id = _ensure_chapter(course["id"], dry_run)

    week_groups = _build_weeks(recordings)
    prev_session_id: Optional[str] = None

    for index, (week_date, items) in enumerate(week_groups, start=1):
        week_id = _ensure_week(offering_id, index, week_date, dry_run)
        for sequence, record in enumerate(items, start=1):
            session_id = _migrate_recording(
                course_id=course["id"],
                chapter_id=chapter_id,
                week_id=week_id,
                sequence_in_week=sequence,
                previous_session_id=prev_session_id,
                recording=record,
                dry_run=dry_run,
            )
            if session_id and session_id != "DRY-SESSION":
                prev_session_id = session_id


def main() -> None:
    args = parse_args()
    sb = get_supabase_client()
    courses = (
        sb.table("courses")
        .select("id,code,title")
        .order("created_at")
        .execute()
        .data
        or []
    )
    if not courses:
        print("No courses found.")
        return

    for course in courses:
        print(f"\nProcessing course {course['code']} ({course['id']})")
        migrate_course(course, args.dry_run)

    print("\nMigration complete.")


if __name__ == "__main__":
    main()
