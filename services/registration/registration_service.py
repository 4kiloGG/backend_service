from core.supabase.client import get_supabase_client
from schemas.registration.account import AccountStatus
from schemas.registration.student import StudentRegistrationRequest
from typing import Any

def _get(obj: Any, key: str, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)

class RegistrationService:
    def __init__(self):
        self.supabase = get_supabase_client()

    def register_student(self, student_data: StudentRegistrationRequest):
        resp = self.supabase.auth.sign_up(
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
        profile["user_id"] = user_id
        profile["role"] = "student"
        profile["account_verified"] = "pending"  # New: set to pending for admin approval
        # Ensure progressive profile fields present
        for k in ["phone", "academic_year", "department"]:
            profile.setdefault(k, None)
        db_response = self.supabase.table("students").insert(profile).execute()
        if getattr(db_response, "error", None):  # supabase-py object
            err = db_response.error
            message = getattr(err, "message", str(err))
            raise ValueError(message)

        session = _get(resp, "session")
        message = (
            "Registration successful. Please check your email to confirm your account."
            if session is None
            else "Registration successful."
        )
        return {
            "id": user_id,
            "status": AccountStatus.PENDING,
            "message": message,
        }
