from supabase import create_client, Client
from core.config import get_settings
import base64, json

_client: Client | None = None

def get_supabase_client() -> Client:
    global _client
    if _client is None:
        settings = get_settings()
        url = str(settings.supabase_url).rstrip("/")
        key = settings.effective_supabase_key
        _client = create_client(url, key)  # type: ignore
    return _client


def _decode_jwt_payload(token: str) -> dict:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return {}
        payload_b64 = parts[1]
        # base64url padding fix
        padding = "=" * (-len(payload_b64) % 4)
        payload_bytes = base64.urlsafe_b64decode(payload_b64 + padding)
        return json.loads(payload_bytes.decode("utf-8"))
    except Exception:
        return {}


def is_service_role_key_configured() -> bool:
    """Return True if the effective Supabase key has role 'service_role'.

    This helps us fail fast for admin-only operations that require bypassing RLS.
    """
    settings = get_settings()
    key = settings.effective_supabase_key
    payload = _decode_jwt_payload(key)
    return (payload.get("role") == "service_role")