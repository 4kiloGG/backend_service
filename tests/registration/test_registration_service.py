from schemas.registration.student import StudentRegistrationRequest
from services.registration import registration_service as rs


class FakeAuth:
    def sign_up(self, creds):
        return {"user": {"id": "user-1"}, "session": {"access_token": "t"}}


class FakeAuthClient:
    auth = FakeAuth()


class FakeTable:
    def __init__(self, rows):
        self.rows = rows

    def insert(self, row):
        self.rows.append(row)
        return self

    def execute(self):
        return None


class FakeDbClient:
    """Has no .auth on purpose: the service must not sign up through the service-role client."""

    def __init__(self):
        self.rows = []

    def table(self, name):
        assert name == "students"
        return FakeTable(self.rows)


def _service(monkeypatch):
    db = FakeDbClient()
    monkeypatch.setattr(rs, "get_supabase_client", lambda: db)
    monkeypatch.setattr(rs, "get_auth_client", lambda: FakeAuthClient())
    return rs.RegistrationService(), db


def _payload():
    return StudentRegistrationRequest.model_validate({
        "first_name": "A", "last_name": "B", "email": "a.ugr-1001-16@aau.edu.et",
        "password": "Password#1", "phone": "+251911000000",
        "department": "Information Systems", "year": 2,
    })


def test_registration_is_pending_by_default(monkeypatch):
    monkeypatch.delenv("AUTO_APPROVE_REGISTRATIONS", raising=False)
    service, db = _service(monkeypatch)
    result = service.register_student(_payload())
    assert db.rows[0]["account_verified"] == "pending"
    assert db.rows[0]["role"] == "student"
    assert result["id"] == "user-1"


def test_registration_auto_approve_flag(monkeypatch):
    monkeypatch.setenv("AUTO_APPROVE_REGISTRATIONS", "true")
    service, db = _service(monkeypatch)
    service.register_student(_payload())
    assert db.rows[0]["account_verified"] == "active"