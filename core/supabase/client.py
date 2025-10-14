from supabase import create_client, Client
from core.config import get_settings

_client: Client | None = None

def get_supabase_client() -> Client:
    global _client
    if _client is None:
        settings = get_settings()
        url = str(settings.supabase_url).rstrip("/")
        key = settings.effective_supabase_key
        _client = create_client(url, key)  # type: ignore
    return _client