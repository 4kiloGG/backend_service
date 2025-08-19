from core.supabase.client import get_supabase_client
from schemas.registration.student import StudentRegistrationRequest

class RegistrationService:
    def __init__(self):
        self.supabase = get_supabase_client()

    def register_student(self, student_data: StudentRegistrationRequest):
        resp = self.supabase.auth.sign_up({
            "email": student_data.email,
            "password": student_data.password
        })
        error = getattr(resp, "error", None) or (resp.get("error") if isinstance(resp, dict) else None)  # type: ignore
        if error:
            msg = getattr(error, "message", None) or (error.get("message") if isinstance(error, dict) else str(error))
            raise ValueError(msg)
        user = getattr(resp, "user", None) or resp.get("user")  # type: ignore
        if not user or not user.get("id"):
            raise ValueError("Failed to create user in Supabase Auth.")

        profile = student_data.model_dump()
        profile.pop("password", None)
        profile["user_id"] = user["id"]
        profile["role"] = "student"
        db_response = self.supabase.table("students").insert(profile).execute()
        if getattr(db_response, "error", None):  # supabase-py object
            err = db_response.error
            message = getattr(err, "message", str(err))
            raise ValueError(message)

        session = getattr(resp, "session", None) or resp.get("session")  # type: ignore
        message = ("Registration successful. Please check your email to confirm your account." if session is None else "Registration successful.")
        return {"id": user["id"], "message": message}
