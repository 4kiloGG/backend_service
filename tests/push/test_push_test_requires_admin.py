from fastapi.testclient import TestClient

from main import app
from security.authz import UserContext, get_current_user


def test_push_test_requires_admin():
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="student-1", role="student")
    try:
        client = TestClient(app)
        resp = client.post("/push/test")
        assert resp.status_code == 403, resp.text
    finally:
        app.dependency_overrides.pop(get_current_user, None)
