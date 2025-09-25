import uuid
from core.supabase.client import get_supabase_client
def get_student_id_by_userid(user_id: str) -> str | None:
    """
    Fetches the student id for a given user_id from the students table using Supabase.

    Args:
        user_id (str): UUID of the user.

    Returns:
        str: Student id (UUID) if found, else None.
    """
    sb = get_supabase_client()
    response = sb.table("students").select("id").eq("user_id", user_id).single().execute()
    data = response.data
    return data["id"] if data else None
