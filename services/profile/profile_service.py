from typing import Any, Optional, Dict
from core.supabase.client import get_supabase_client

def _get(obj: Any, key: str, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


class ProfileService:
    def __init__(self):
        self.supabase = get_supabase_client()

    def _fetch_row(self, user_id: str) -> Optional[Dict[str, Any]]:
        resp = (
            self.supabase.table("students")
            .select("*")
            .eq("user_id", user_id)
            .single()
            .execute()
        )
        data = _get(resp, "data")
        return data

    def get_profile(self, user_id: str):
        row = self._fetch_row(user_id)
        if not row:
            return None, False
        complete = self.is_complete(row)
        return row, complete

    def update_profile(self, user_id: str, updates: dict):
        if not updates:
            row = self._fetch_row(user_id)
            return row, self.is_complete(row) if row else False
        resp = (
            self.supabase.table("students")
            .update(updates)
            .eq("user_id", user_id)
            .execute()
        )
        error = _get(resp, "error")
        if error:
            msg = _get(error, "message") or str(error)
            raise ValueError(msg)
        # Some versions of supabase-py may not return updated row; refetch explicitly
        row = self._fetch_row(user_id)
        return row, self.is_complete(row) if row else False

    @staticmethod
    def is_complete(row: Optional[dict]) -> bool:
        if not row:
            return False
        required = [row.get("phone"), row.get("academic_year"), row.get("department")]
        return all(v is not None and str(v).strip() != "" for v in required)
