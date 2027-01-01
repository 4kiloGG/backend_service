import logging
from supabase import AuthError, AuthRetryableError, AuthUnknownError
from core.supabase.client import get_supabase_client, get_auth_client
from schemas.auth.auth import AuthLoginRequest
from security.authz import VALID_ROLES
from typing import Any
from core.metrics import record_event
from utils.jwt import AuthUnavailable

logger = logging.getLogger(__name__)

def _get(obj: Any, key: str, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)

def _supabase_unavailable(exc: AuthError) -> bool:
    """No answer, a server error or a rate limit, as opposed to Supabase refusing the token."""
    if isinstance(exc, (AuthRetryableError, AuthUnknownError)):
        return True
    status = getattr(exc, "status", None)
    return isinstance(status, int) and (status == 429 or status >= 500)


class AuthService:
    def __init__(self):
        self.supabase = get_supabase_client()
        self.auth_client = get_auth_client()

    def login(self, credentials: AuthLoginRequest):
        try:
            resp = self.auth_client.auth.sign_in_with_password(
                {"email": credentials.email, "password": credentials.password}
            )
        except AuthError as e:
            msg = (getattr(e, "message", None) or str(e) or "").lower()
            code = getattr(e, "code", None) or getattr(e, "status", None)
            record_event('auth_login_failure')
            if "email not confirmed" in msg or code == "email_not_confirmed":
                raise PermissionError("Email not verified. Please check your inbox.")
            if _supabase_unavailable(e):
                raise AuthUnavailable("Login is not available right now. Please try again in a few minutes.") from e
            raise ValueError("Invalid email or password.")

        session = _get(resp, "session")
        user = _get(resp, "user")
        if not session or not user:
            raise ValueError("Invalid email or password.")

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
                .select("phone,academic_year,batch_year,department,account_verified,role")
                .eq("user_id", user_id)
                .single()
                .execute()
            )
            data = _get(prof_resp, "data") or {}
            db_role = data.get("role")
            if db_role in VALID_ROLES:
                role = db_role
            has_year_or_batch = data.get("batch_year") is not None or bool(str(data.get("academic_year") or "").strip())
            profile_complete = has_year_or_batch and all(
                v is not None and str(v).strip() != "" for v in [data.get("phone"), data.get("department")]
            )
            account_status = data.get("account_verified", "active")
        except Exception as exc:
            logger.warning("auth login students lookup failed for user %s: %s", user_id, exc)

        # Check account status: allow active and graduated (read-only) users to login
        if account_status not in ("active", "graduated"):
            # Pending or rejected accounts are forbidden
            if account_status == "pending":
                raise PermissionError("Account is pending approval. Please wait for admin approval.")
            elif account_status == "rejected":
                raise PermissionError("Account registration was rejected. Contact support.")
            elif account_status == "disabled":
                raise PermissionError("Account is disabled. Contact support.")
            else:
                raise PermissionError("Account is not active.")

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
        try:
            resp = self.auth_client.auth.refresh_session(refresh_token)  # type: ignore[attr-defined]
        except AuthError as exc:
            record_event("auth_refresh_failure")
            if _supabase_unavailable(exc):
                raise RuntimeError("Supabase did not answer the refresh.") from exc
            raise ValueError("Invalid or expired refresh token.") from exc
        error = _get(resp, "error")
        if error:
            msg = _get(error, "message") or str(error)
            record_event("auth_refresh_failure")
            raise ValueError(msg)
        session = _get(resp, "session")
        user = _get(resp, "user")
        if not session or not user:
            raise ValueError("Invalid refresh response")
        access_token = _get(session, "access_token") or _get(session, "accessToken")
        new_refresh = _get(session, "refresh_token") or _get(session, "refreshToken") or refresh_token
        user_id = _get(user, "id")
        if not user_id or not access_token:
            raise ValueError("Incomplete session data returned.")
        role = "student"
        try:
            prof_resp = (
                self.supabase.table("students")
                .select("phone,academic_year,batch_year,department,account_verified,role")
                .eq("user_id", user_id)
                .maybe_single()
                .execute()
            )
            data = _get(prof_resp, "data")
        except Exception as exc:
            logger.warning("auth refresh students lookup failed for user %s: %s", user_id, exc)
            raise RuntimeError("Unable to verify account status.") from exc

        if not data:
            raise PermissionError("profile_required")

        db_role = data.get("role")
        if db_role in VALID_ROLES:
            role = db_role
        has_year_or_batch = data.get("batch_year") is not None or bool(str(data.get("academic_year") or "").strip())
        profile_complete = has_year_or_batch and all(
            v is not None and str(v).strip() != "" for v in [data.get("phone"), data.get("department")]
        )

        account_status = data.get("account_verified")
        if account_status not in ("active", "graduated"):
            if account_status == "pending":
                raise PermissionError("Account is pending approval. Please wait for admin approval.")
            elif account_status == "rejected":
                raise PermissionError("Account registration was rejected. Contact support.")
            elif account_status == "disabled":
                raise PermissionError("Account is disabled. Contact support.")
            else:
                raise PermissionError("Account is not active.")

        record_event("auth_refresh_success")
        return {
            "access_token": access_token,
            "refresh_token": new_refresh,
            "user_id": user_id,
            "role": role,
            "profile_complete": profile_complete,
            "account_status": account_status,
        }
