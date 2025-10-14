from typing import Any, Optional, Dict, Tuple
import logging
import uuid

from fastapi import UploadFile

from core.config import get_settings
from core.supabase.client import get_supabase_client
from services.media import (
    build_profile_url,
    ensure_profile_bucket,
    validate_mime,
)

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


ALLOWED_GENDERS = {"male", "female", "other"}
ALLOWED_LANGUAGES = {"english", "amharic", "oromiffa", "tigrigna"}


class ProfileService:
    def __init__(self):
        self.supabase = get_supabase_client()
        self.logger = logging.getLogger(__name__)

    def _decorate_row(self, row: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not row:
            return row
        decorated = dict(row)
        decorated["profile_image_url"] = build_profile_url(decorated.get("profile_image_path"))
        return decorated

    def _fetch_row(self, user_id: str) -> Optional[Dict[str, Any]]:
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
                return self._decorate_row(data[0])
            return self._decorate_row(data)
        except APIError as e:  # Handle PGRST116 (no rows) gracefully
            code = getattr(e, "code", "")
            if code == "PGRST116":
                return None
            raise

    def get_profile(self, user_id: str):
        row = self._fetch_row(user_id)
        if not row:
            return None, False
        complete = self.is_complete(row)
        return self._decorate_row(row), complete

    def update_profile(self, user_id: str, updates: dict):
        if not updates:
            row = self._fetch_row(user_id)
            return row, self.is_complete(row) if row else False
        # Filter unexpected keys to avoid accidental column creation attempts
        allowed = {
            k: v
            for k, v in updates.items()
            if k in {"phone", "academic_year", "department", "gender", "language", "profile_image_path"}
        }
        if not allowed:
            row = self._fetch_row(user_id)
            return row, self.is_complete(row) if row else False

        if "gender" in allowed and allowed["gender"] is not None:
            gender_val = str(allowed["gender"]).lower()
            if gender_val not in ALLOWED_GENDERS:
                raise ValueError("invalid_gender")
            allowed["gender"] = gender_val
        if "language" in allowed and allowed["language"] is not None:
            language_val = str(allowed["language"]).lower()
            if language_val not in ALLOWED_LANGUAGES:
                raise ValueError("invalid_language")
            allowed["language"] = language_val
        if "profile_image_path" in allowed and allowed["profile_image_path"] is not None:
            path_val = str(allowed["profile_image_path"]).strip()
            if not path_val:
                raise ValueError("invalid_profile_image_path")
            allowed["profile_image_path"] = path_val

        # Ensure row exists; create if missing (defensive against race or legacy accounts)
        existing = self._fetch_row(user_id)
        if existing is None:
            base = {
                "user_id": user_id,
                "role": "student",
                "phone": None,
                "academic_year": None,
                "department": None,
                "gender": None,
                "language": None,
                "profile_image_path": None,
            }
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
        required = [
            row.get("phone"),
            row.get("academic_year"),
            row.get("department"),
            row.get("gender"),
            row.get("language"),
            row.get("profile_image_path"),
        ]
        return all(v is not None and str(v).strip() != "" for v in required)

    async def set_profile_photo(self, user_id: str, upload: UploadFile) -> Tuple[Optional[Dict[str, Any]], bool]:
        if upload is None:
            raise ValueError("file_required")
        content_type = upload.content_type or "image/jpeg"
        validate_mime(content_type, allow_audio=False)

        data = await upload.read()
        if not data:
            raise ValueError("empty_file")
        if len(data) > 4 * 1024 * 1024:
            raise ValueError("file_too_large")

        settings = get_settings()
        ensure_profile_bucket()
        ext_map = {
            "image/jpeg": ".jpg",
            "image/png": ".png",
            "image/webp": ".webp",
        }
        ext = ext_map.get(content_type, ".jpg")
        file_id = uuid.uuid4().hex + ext
        relative_path = f"profiles/{user_id}/{file_id}"

        try:
            self.supabase.storage.from_(settings.profile_bucket).upload(
                path=relative_path,
                file=data,
                file_options={
                    "content-type": content_type,
                    "cache-control": "public, max-age=31536000, immutable",
                    "upsert": "true",
                },
            )
        except Exception as exc:  # pragma: no cover - storage client error surfaces as generic Exception
            self.logger.exception("Profile image upload failed for user %s", user_id)
            raise ValueError("upload_failed") from exc

        row, complete = self.update_profile(user_id, {"profile_image_path": relative_path})
        return row, complete
