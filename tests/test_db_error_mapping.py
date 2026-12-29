from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from main import app


def _raising(code):
    def endpoint():
        raise APIError({"message": "boom", "code": code, "hint": None, "details": None})
    return endpoint


app.add_api_route("/_t/bad-uuid", _raising("22P02"), methods=["GET"])
app.add_api_route("/_t/no-row", _raising("PGRST116"), methods=["GET"])
app.add_api_route("/_t/missing-column", _raising("42703"), methods=["GET"])
client = TestClient(app, raise_server_exceptions=False)


def test_invalid_uuid_is_422():
    r = client.get("/_t/bad-uuid")
    assert r.status_code == 422 and r.json()["error"]["code"] == "422"


def test_no_row_is_404():
    assert client.get("/_t/no-row").status_code == 404


def test_schema_error_stays_500():
    assert client.get("/_t/missing-column").status_code == 500
