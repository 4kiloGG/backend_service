"""Validation errors (422) use the same error envelope as every other error."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_missing_body_field_uses_the_envelope(login):
    resp = login("course_manager").post("/courses/course-1/resources", json={"title": "t", "resource_type": "link", "url": "https://example.com"})
    assert resp.status_code == 422
    body = resp.json()
    assert "detail" not in body
    assert body["error"]["code"] == "422"
    assert "block_id" in body["error"]["message"]
    assert {"field": "block_id", "location": "body", "message": "Field required"} in body["error"]["fields"]
    assert body["request_id"]


def test_model_rule_message_drops_the_pydantic_prefix(login):
    resp = login("course_manager").post("/courses/course-1/resources", json={"title": "t", "resource_type": "link", "block_id": "b-1"})
    assert resp.status_code == 422
    fields = resp.json()["error"]["fields"]
    assert fields and not fields[0]["message"].startswith("Value error, ")


def test_bad_query_parameter_uses_the_envelope():
    from main import app

    resp = TestClient(app).get("/blog/posts?limit=0")
    assert resp.status_code == 422
    error = resp.json()["error"]
    assert error["code"] == "422"
    assert error["fields"][0]["field"] == "limit"
    assert error["fields"][0]["location"] == "query"


def test_swagger_documents_the_envelope_for_422():
    from main import app

    spec = app.openapi()
    ref = spec["paths"]["/courses/{course_id}/resources"]["post"]["responses"]["422"]["content"]["application/json"]["schema"]["$ref"]
    schema = spec["components"]["schemas"][ref.rsplit("/", 1)[-1]]
    assert set(schema["properties"]) == {"error", "request_id"}
    assert "HTTPValidationError" not in spec["components"]["schemas"]
