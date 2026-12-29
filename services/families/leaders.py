"""
Leader candidate upsert and fetch logic.
"""
from typing import List
from fastapi import HTTPException
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all
from schemas.family import LeaderCandidatesUpsertRequest, LeaderCandidatesResponse
from .core import _validate_students_exist

def upsert_leader_candidates(payload: LeaderCandidatesUpsertRequest, submitted_by: str) -> LeaderCandidatesResponse:
    sb = get_supabase_client()
    all_ids = payload.mother_ids + payload.father_ids + payload.apostle_ids
    _validate_students_exist(all_ids)
    types = []
    if payload.mother_ids: types.append('mother')
    if payload.father_ids: types.append('father')
    if payload.apostle_ids: types.append('apostle')
    if types:
        sb.table("leader_candidate_submissions").delete().in_("type", types).execute()  # type: ignore
    rows = []
    rows += [{"student_id": sid, "type": "mother", "submitted_by": submitted_by} for sid in payload.mother_ids]
    rows += [{"student_id": sid, "type": "father", "submitted_by": submitted_by} for sid in payload.father_ids]
    rows += [{"student_id": sid, "type": "apostle", "submitted_by": submitted_by} for sid in payload.apostle_ids]
    if rows:
        sb.table("leader_candidate_submissions").insert(rows).execute()
    return get_leader_candidates()

def get_leader_candidates() -> LeaderCandidatesResponse:
    sb = get_supabase_client()
    rows = read_all(lambda: sb.table("leader_candidate_submissions").select("student_id,type"))
    mothers: List[str] = []
    fathers: List[str] = []
    apostles: List[str] = []
    for r in rows:
        t = r.get("type")
        sid = r.get("student_id")
        if t == 'mother': mothers.append(sid)
        elif t == 'father': fathers.append(sid)
        elif t == 'apostle': apostles.append(sid)
    return LeaderCandidatesResponse(mothers=mothers, fathers=fathers, apostles=apostles)
