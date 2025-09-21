from typing import Any, Optional, Dict
from core.supabase.client import get_supabase_client
import uuid

try:
    from postgrest.exceptions import APIError  # type: ignore
except Exception:  # pragma: no cover
    APIError = Exception  # fallback

def _get(obj: Any, key: str, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


class ProfileService:
    def __init__(self):
        self.supabase = get_supabase_client()

    def _fetch_row(self, user_id: uuid.UUID) -> Optional[Dict[str, Any]]:
        """Fetch a single student row; return None if not found instead of raising."""
        try:
            resp = (
                self.supabase.table("students")
                .select("*")
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
            data = _get(resp, "data")
            if isinstance(data, list):
                if not data:
                    return None
                return data[0]
            return data
        except APIError as e:  # Handle PGRST116 (no rows) gracefully
            code = getattr(e, "code", "")
            if code == "PGRST116":
                return None
            raise

    def get_profile(self, user_id: uuid.UUID):
        row = self._fetch_row(user_id)
        if not row:
            return None, False
        complete = self.is_complete(row)
        return row, complete

    def update_profile(self, user_id: uuid.UUID, updates: dict):
        if not updates:
            row = self._fetch_row(user_id)
            return row, self.is_complete(row) if row else False
        # Filter unexpected keys to avoid accidental column creation attempts
        allowed = {k: v for k, v in updates.items() if k in {"phone", "academic_year", "department"}}
        if not allowed:
            row = self._fetch_row(user_id)
            return row, self.is_complete(row) if row else False

        # Ensure row exists; create if missing (defensive against race or legacy accounts)
        existing = self._fetch_row(user_id)
        if existing is None:
            base = {"user_id": user_id, "role": "student", "phone": None, "academic_year": None, "department": None}
            base.update(allowed)
            ins = self.supabase.table("students").insert(base).execute()
            err = _get(ins, "error")
            if err:
                msg = _get(err, "message") or str(err)
                raise ValueError(msg)
            row = self._fetch_row(user_id)
        else:
            resp = (
                self.supabase.table("students")
                .update(allowed)
                .eq("user_id", user_id)
                .execute()
            )
            error = _get(resp, "error")
            if error:
                msg = _get(error, "message") or str(error)
                raise ValueError(msg)
            row = self._fetch_row(user_id)
        return row, self.is_complete(row) if row else False

    @staticmethod
    def is_complete(row: Optional[dict]) -> bool:
        if not row:
            return False
        required = [row.get("phone"), row.get("academic_year"), row.get("department")]
        return all(v is not None and str(v).strip() != "" for v in required)
