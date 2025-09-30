from core.supabase.client import get_supabase_client
from schemas.auth.auth import AuthLoginRequest
from typing import Any
from core.metrics import record_event


def _get(obj: Any, key: str, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)

class AuthService:
    def __init__(self):
        self.supabase = get_supabase_client()

    def login(self, credentials: AuthLoginRequest):
        resp = self.supabase.auth.sign_in_with_password(
                {"email": credentials.email, "password": credentials.password}
            )

        # supabase-py returns AuthResponse with attributes: user, session, error
        error = _get(resp, "error")
        if error:
            msg = _get(error, "message") or str(error)
            record_event('auth_login_failure')
            raise ValueError(msg)

        session = _get(resp, "session")
        user = _get(resp, "user")
        if not session or not user:
            raise ValueError("Authentication failed.")

        access_token = _get(session, "access_token") or _get(session, "accessToken")
        refresh_token = _get(session, "refresh_token") or _get(session, "refreshToken") or ""
        user_id = _get(user, "id")
        user_metadata = _get(user, "user_metadata") or {}
        if not user_id or not access_token:
            raise ValueError("Incomplete session data returned.")
        role = _get(user_metadata, "role", "student")
        # Determine profile completeness (best-effort; ignore failures)
        profile_complete = False
        account_status = "pending"  # default fallback
        try:
            prof_resp = (
                self.supabase.table("students")
                .select("phone,academic_year,department,account_verified")
                .eq("user_id", user_id)
                .single()
                .execute()
            )
            data = _get(prof_resp, "data") or {}
            req = [data.get("phone"), data.get("academic_year"), data.get("department")]
            profile_complete = all(v is not None and str(v).strip() != "" for v in req)
            account_status = data.get("account_verified", "active")
        except Exception:
            pass

        # Check account status: only allow active users to login
        if account_status != "active":
            raise ValueError("Account is pending approval. Please wait for admin approval.")

        record_event('auth_login_success')
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "user_id": user_id,
            "role": role,
            "profile_complete": profile_complete,
            "account_status": account_status,
        }

    def refresh(self, refresh_token: str):
        if not refresh_token:
            raise ValueError("Missing refresh token")
        # Exchange refresh token via supabase-py. The client has refresh_session.
        resp = self.supabase.auth.refresh_session(refresh_token)  # type: ignore[attr-defined]
        error = _get(resp, "error")
        if error:
            msg = _get(error, "message") or str(error)
            record_event('auth_refresh_failure')
            raise ValueError(msg)
        session = _get(resp, "session")
        user = _get(resp, "user")
        if not session or not user:
            raise ValueError("Invalid refresh response")
        access_token = _get(session, "access_token") or _get(session, "accessToken")
        new_refresh = _get(session, "refresh_token") or _get(session, "refreshToken") or refresh_token
        user_id = _get(user, "id")
        user_metadata = _get(user, "user_metadata") or {}
        if not user_id or not access_token:
            raise ValueError("Incomplete session data returned.")
        role = _get(user_metadata, "role", "student")
        profile_complete = False
        account_status = "active"  # default fallback
        try:
            prof_resp = (
                self.supabase.table("students")
                .select("phone,academic_year,department,account_verified")
                .eq("user_id", user_id)
                .single()
                .execute()
            )
            data = _get(prof_resp, "data") or {}
            req = [data.get("phone"), data.get("academic_year"), data.get("department")]
            profile_complete = all(v is not None and str(v).strip() != "" for v in req)
            account_status = data.get("account_verified", "active")
        except Exception:
            pass
        record_event('auth_refresh_success')
        return {
            "access_token": access_token,
            "refresh_token": new_refresh,
            "user_id": user_id,
            "role": role,
            "profile_complete": profile_complete,
            "account_status": account_status,
        }
