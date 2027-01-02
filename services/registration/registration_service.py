import logging
import os
from typing import Any

from supabase_auth.errors import AuthApiError

from core import clock
from core.supabase.client import get_auth_client, get_supabase_client
from schemas.registration.account import AccountStatus
from schemas.registration.student import (
    STUDENT_EMAIL_ERROR,
    AdminStudentCreateRequest,
    StudentProfileFields,
    StudentRegistrationRequest,
    is_student_email,
)
from services.batch import validate_self_selected_batch
from services.member_id import ensure_member_id
from utils.ethiopian_calendar import ethiopian_year, normalize_year_of_study

logger = logging.getLogger("api")


def _get(obj: Any, key: str, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _auto_approve_enabled() -> bool:
    """Dev/test only: new registrations become active immediately. Off by default."""
    return os.getenv("AUTO_APPROVE_REGISTRATIONS", "false").strip().lower() in ("1", "true", "yes")


class RegistrationService:
    def __init__(self):
        # Service-role client: database writes only. It must never sign users up or in,
        # otherwise it takes over that user's session and loses service-role access (RLS errors).
        self.supabase = get_supabase_client()

    def _profile_from(self, student_data: StudentProfileFields, self_selected: bool = False) -> dict:
        """self_selected: the student chose the batch themselves, so it must be a year still in the program."""
        # Normalize and prepare profile dict. Use by_alias to capture legacy 'year' if provided.
        profile = student_data.model_dump(by_alias=True)
        profile.pop("password", None)
        # If legacy 'year' key present (alias), map to academic_year and drop original.
        if "year" in profile and profile.get("academic_year") is None:
            profile["academic_year"] = profile.pop("year")
        else:
            profile.pop("year", None)
        # Coerce academic_year to string for consistency if provided as int.
        if profile.get("academic_year") is not None:
            profile["academic_year"] = str(profile["academic_year"]).strip()

        current_ec = ethiopian_year(clock.now().date())
        if student_data.batch_year is not None:
            if student_data.batch_year > current_ec:
                raise ValueError("batch_year_in_future")
            if self_selected:
                validate_self_selected_batch(student_data.batch_year, self.supabase)
            profile["batch_year"] = student_data.batch_year
        elif profile.get("academic_year") is not None:
            derived_year = normalize_year_of_study(profile["academic_year"])
            if derived_year is not None:
                profile["batch_year"] = current_ec - derived_year + 1
            else:
                profile["batch_year"] = None
        else:
            profile["batch_year"] = None
        profile["joined_on"] = (student_data.joined_on or clock.now().date()).isoformat()

        for k in ["phone", "academic_year", "department"]:
            profile.setdefault(k, None)
        return profile

    def _insert_profile(self, profile: dict, user_id: str):
        try:
            return self.supabase.table("students").insert(profile).execute()
        except Exception:
            # Don't leave an auth user without a profile: a retry would fail with "User already registered".
            try:
                self.supabase.auth.admin.delete_user(user_id)
            except Exception:
                logger.warning("registration_rollback_failed", exc_info=True)
            raise

    def admin_create_student(self, data: AdminStudentCreateRequest) -> dict:
        """An admin adds a student with any email; no check of the address, active immediately."""
        profile = self._profile_from(data)  # validates before any account is created
        try:
            resp = self.supabase.auth.admin.create_user(
                {"email": data.email, "password": data.password, "email_confirm": True}
            )
        except AuthApiError as exc:
            if exc.code == "email_exists":
                raise ValueError("An account with this email already exists.") from exc
            raise
        user_id = _get(_get(resp, "user"), "id")
        if not user_id:
            raise ValueError("Failed to create user in Supabase Auth.")
        profile.update(user_id=user_id, role="student", account_verified=AccountStatus.ACTIVE.value)
        ins = self._insert_profile(profile, user_id)
        rows = _get(ins, "data") or []
        student_id = str(rows[0]["id"]) if rows else ""
        if student_id and profile.get("batch_year") is not None:
            ensure_member_id(self.supabase, student_id, int(profile["batch_year"]))
        return {"id": user_id, "student_id": student_id, "status": AccountStatus.ACTIVE}

    def register_student(self, student_data: StudentRegistrationRequest):
        if not is_student_email(student_data.email):
            raise ValueError(STUDENT_EMAIL_ERROR)
        profile = self._profile_from(student_data, self_selected=True)  # validates before any account is created
        resp = get_auth_client().auth.sign_up(
            {"email": student_data.email, "password": student_data.password}
        )
        error = _get(resp, "error")
        if error:
            msg = _get(error, "message") or str(error)
            raise ValueError(msg)
        user = _get(resp, "user")
        user_id = _get(user, "id")
        if not user or not user_id:
            raise ValueError("Failed to create user in Supabase Auth.")

        status = AccountStatus.ACTIVE if _auto_approve_enabled() else AccountStatus.PENDING
        profile["user_id"] = user_id
        profile["role"] = "student"
        profile["account_verified"] = status.value
        ins = self._insert_profile(profile, user_id)

        if status == AccountStatus.ACTIVE and profile.get("batch_year") is not None:
            ins_data = _get(ins, "data")
            created_id = ins_data[0].get("id") if isinstance(ins_data, list) and ins_data else None
            if created_id:
                ensure_member_id(self.supabase, str(created_id), int(profile["batch_year"]))

        session = _get(resp, "session")
        message = (
            "Registration successful. Please check your email to confirm your account."
            if session is None
            else "Registration successful."
        )
        return {"id": user_id, "status": status, "message": message}