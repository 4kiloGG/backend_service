from fastapi import HTTPException
from typing import Any, Optional, Dict, Tuple
import logging
import uuid

from fastapi import UploadFile

from core import clock
from core.config import get_settings
from core.supabase.client import get_supabase_client
from services.batch import record_batch_change
from services.member_id import ensure_member_id
from services.notifications.channels.telegram import normalize_telegram_username
from services.media import (
    build_profile_url,
    ensure_profile_bucket,
    validate_mime,
)
from utils.ethiopian_calendar import ethiopian_year, student_year_of_study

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
        decorated["year_of_study"] = student_year_of_study(decorated, ethiopian_year(clock.now().date()))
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
            if k in {
                "first_name",
                "last_name",
                "phone",
                "academic_year",
                "batch_year",
                "department",
                "gender",
                "language",
                "profile_image_path",
                "telegram_username",
            }
        }
        if not allowed:
            row = self._fetch_row(user_id)
            return row, self.is_complete(row) if row else False

        if "first_name" in allowed and allowed["first_name"] is not None:
            first_name_val = str(allowed["first_name"]).strip()
            if not first_name_val:
                raise ValueError("invalid_first_name")
            allowed["first_name"] = first_name_val
        if "last_name" in allowed and allowed["last_name"] is not None:
            last_name_val = str(allowed["last_name"]).strip()
            if not last_name_val:
                raise ValueError("invalid_last_name")
            allowed["last_name"] = last_name_val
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
        if "telegram_username" in allowed:
            allowed["telegram_username"] = normalize_telegram_username(allowed["telegram_username"])

        # Ensure row exists; create if missing (defensive against race or legacy accounts)
        existing = self._fetch_row(user_id)
        if existing and existing.get("account_verified") == "graduated":
            raise HTTPException(status_code=403, detail="account_graduated")
        self_selected_batch: Optional[int] = None
        self_selected_joined: Optional[str] = None
        if "batch_year" in allowed and allowed["batch_year"] is not None:
            new_batch = int(allowed["batch_year"])
            current_ec = ethiopian_year(clock.now().date())
            if new_batch > current_ec:
                raise ValueError("batch_year_in_future")
            existing_batch = existing.get("batch_year") if existing else None
            if existing_batch is not None:
                if new_batch != existing_batch:
                    raise HTTPException(status_code=403, detail="batch_change_requires_admin_or_repeat")
                allowed.pop("batch_year", None)
            else:
                self_selected_batch = new_batch
                self_selected_joined = (existing.get("joined_on") if existing else None) or clock.now().date().isoformat()
                allowed["batch_year"] = new_batch
                allowed["joined_on"] = self_selected_joined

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
            if allowed:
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

        if self_selected_batch is not None and row and row.get("id"):
            record_batch_change(
                self.supabase,
                student_id=str(row["id"]),
                from_batch_year=None,
                to_batch_year=self_selected_batch,
                joined_on=self_selected_joined,
                reason="self_selected",
                changed_by=user_id,
            )
            if row.get("account_verified") in ("active", "graduated"):
                ensure_member_id(self.supabase, str(row["id"]), self_selected_batch)
                row = self._fetch_row(user_id)
        return row, self.is_complete(row) if row else False

    @staticmethod
    def is_complete(row: Optional[dict]) -> bool:
        if not row:
            return False
        has_year_or_batch = row.get("batch_year") is not None or bool(str(row.get("academic_year") or "").strip())
        required = [
            row.get("phone"),
            row.get("department"),
            row.get("gender"),
            row.get("language"),
            row.get("profile_image_path"),
        ]
        return has_year_or_batch and all(v is not None and str(v).strip() != "" for v in required)

    def set_profile_photo(self, user_id: str, upload: UploadFile) -> Tuple[Optional[Dict[str, Any]], bool]:
        if upload is None:
            raise ValueError("file_required")
        content_type = upload.content_type or "image/jpeg"
        validate_mime(content_type, allow_audio=False)

        data = upload.file.read()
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
            raise HTTPException(status_code=502, detail="storage_unavailable") from exc

        row, complete = self.update_profile(user_id, {"profile_image_path": relative_path})
        return row, complete

    def get_profile_photo_signed_url(self, user_id: str, expires_in: int = 3600) -> str:
        """Get a signed URL for the user's profile photo."""
        row = self._fetch_row(user_id)
        if not row:
            raise ValueError("profile_not_found")
        path = row.get("profile_image_path")
        if not path:
            raise ValueError("no_profile_photo")
        settings = get_settings()
        try:
            signed = self.supabase.storage.from_(settings.profile_bucket).create_signed_url(path, expires_in)
            self.logger.debug(f"Raw signed URL response type: {type(signed)}, value: {signed}")
            
            # Handle different response formats from supabase-py
            if isinstance(signed, str):
                url = signed
            elif isinstance(signed, dict):
                url = signed.get("signedURL") or signed.get("signed_url") or signed.get("signedUrl") or signed.get("url")
            else:
                # Try to get attribute if it's an object
                url = getattr(signed, "signedURL", None) or getattr(signed, "signed_url", None) or getattr(signed, "url", None)
            
            if not url:
                self.logger.warning(f"Signed URL response format unexpected: {type(signed)} = {signed}")
                raise RuntimeError("no_signed_url")
            
            # Ensure it's a full URL (not relative)
            if isinstance(url, str) and not url.startswith("http"):
                # If it's a relative path, construct full URL
                base = str(settings.supabase_url).rstrip('/')
                url = f"{base}{url}" if url.startswith('/') else f"{base}/{url}"
            
            self.logger.debug(f"Final signed URL: {url[:100]}...")  # Log first 100 chars
            return url
        except Exception as exc:
            self.logger.exception("Failed to create signed URL for profile photo")
            raise ValueError("signed_url_failed") from exc