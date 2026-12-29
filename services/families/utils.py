"""
Utility functions for family shuffling and allocation.
"""
from typing import List, Dict, Any, Tuple
from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all
from utils.ethiopian_calendar import ethiopian_year, student_batch_year

_INACTIVE_STATUSES = {"graduated", "pending", "rejected", "disabled"}


def _fetch_students_pool(exclude_ids: List[str]) -> List[Dict[str, Any]]:
    sb = get_supabase_client()
    rows = read_all(lambda: sb.table("students").select("id,department,academic_year,batch_year,account_verified"))
    pool = [
        r for r in rows
        if r["id"] not in exclude_ids and r.get("account_verified") not in _INACTIVE_STATUSES
    ]
    pool.sort(key=lambda r: r["id"])
    return pool

def _build_family_shells(mothers: List[str], fathers: List[str], existing_count: int) -> List[Dict[str, Any]]:
    shells: List[Dict[str, Any]] = []
    n = max(len(mothers), len(fathers))
    for i in range(n):
        seq = existing_count + i + 1
        shells.append({
            "temp_code": f"F{str(seq).zfill(2)}",
            "mother_id": mothers[i] if i < len(mothers) else None,
            "father_id": fathers[i] if i < len(fathers) else None,
            "members": []
        })
    return shells

def _group_students(pool: List[Dict[str, Any]]) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    current_ec = ethiopian_year(clock.now().date())
    buckets: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in pool:
        dept = r.get("department") or "unknown"
        batch = student_batch_year(r, current_ec)
        year = f"Batch {batch}" if batch is not None else (r.get("academic_year") or "unknown")
        key = (dept, year)
        buckets.setdefault(key, []).append(r)
    return buckets

def _shuffle_bucket(bucket: List[Dict[str, Any]], seed: str, salt: str) -> None:
    import random
    rng = random.Random(seed + ":" + salt)
    rng.shuffle(bucket)

def _distribute_students(shells: List[Dict[str, Any]], buckets: Dict[Tuple[str, str], List[Dict[str, Any]]], seed: str) -> None:
    for key, bucket in buckets.items():
        _shuffle_bucket(bucket, seed, f"{key[0]}:{key[1]}")
        while bucket:
            shells.sort(key=lambda s: (len(s["members"]) + (1 if s.get("mother_id") else 0) + (1 if s.get("father_id") else 0)))
            for shell in shells:
                if not bucket:
                    break
                student = bucket.pop()
                shell["members"].append(student)
