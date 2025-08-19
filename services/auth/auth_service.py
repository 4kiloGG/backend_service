from core.supabase.client import get_supabase_client
from schemas.auth.auth import AuthLoginRequest

class AuthService:
    def __init__(self):
        self.supabase = get_supabase_client()

    def login(self, credentials: AuthLoginRequest):
        resp = self.supabase.auth.sign_in_with_password({
            "email": credentials.email,
            "password": credentials.password
        })
        # Newer supabase-py returns an AuthResponse object; normalize to dict access.
        error = getattr(resp, "error", None) or (resp.get("error") if isinstance(resp, dict) else None)  # type: ignore
        if error:
            # error may be object or dict
            msg = getattr(error, "message", None) or (error.get("message") if isinstance(error, dict) else str(error))
            raise ValueError(msg)
        session = getattr(resp, "session", None) or resp.get("session")  # type: ignore
        user = getattr(resp, "user", None) or resp.get("user")  # type: ignore
        if not session or not user:
            raise ValueError("Authentication failed.")
        role = (user.get("user_metadata", {}) if isinstance(user, dict) else getattr(user, "user_metadata", {}) ).get("role", "student")  # type: ignore
        return {
            "access_token": session["access_token"],
            "refresh_token": session.get("refresh_token"),
            "user_id": user["id"],
            "role": role
        }
