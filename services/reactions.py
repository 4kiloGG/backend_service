from typing import Dict, Optional
from fastapi import HTTPException
from core.supabase.client import get_supabase_client
from schemas.reactions import ALLOWED_REACTIONS
from core.metrics import record_event


def _table():
    return get_supabase_client().table("reactions")


def set_reaction(user_id: str, target_type: str, target_id: str, reaction: str) -> Dict[str, object]:
    if reaction not in ALLOWED_REACTIONS:
        raise HTTPException(status_code=400, detail="invalid_reaction")
    # Upsert-like behavior: delete existing row then insert new
    sb = get_supabase_client()
    try:
        sb.table("reactions").delete().eq("user_id", user_id).eq("target_type", target_type).eq("target_id", target_id).execute()
        insert_data = {
            "user_id": user_id,
            "target_type": target_type,
            "target_id": target_id,
            "reaction": reaction,
        }
        sb.table("reactions").insert(insert_data).execute()
    except Exception:
        record_event("reaction_set_failed")
        raise HTTPException(status_code=500, detail="reaction_set_failed")
    record_event("reaction_set")
    return get_reaction_summary(user_id, target_type, target_id)


def remove_reaction(user_id: str, target_type: str, target_id: str) -> Dict[str, object]:
    try:
        _table().delete().eq("user_id", user_id).eq("target_type", target_type).eq("target_id", target_id).execute()
    except Exception:
        record_event("reaction_remove_failed")
        raise HTTPException(status_code=500, detail="reaction_remove_failed")
    record_event("reaction_removed")
    return get_reaction_summary(user_id, target_type, target_id)


def get_reaction_summary(user_id: Optional[str], target_type: str, target_id: str) -> Dict[str, object]:
    # Fetch all reactions for the target and build counts + my_reaction
    try:
        resp = _table().select("user_id, reaction").eq("target_type", target_type).eq("target_id", target_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="reaction_summary_failed")
    rows = resp.data or []
    counts: Dict[str, int] = {}
    my_reaction: Optional[str] = None
    for row in rows:
        r = row.get("reaction")
        if not r:
            continue
        counts[r] = counts.get(r, 0) + 1
        if user_id and row.get("user_id") == user_id:
            my_reaction = r
    return {"counts": counts, "my_reaction": my_reaction}
