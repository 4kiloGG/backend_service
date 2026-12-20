"""POST /courses/{course_id}/resources documents what it needs: a block, and a URL or storage path."""

from __future__ import annotations

import pytest


@pytest.mark.parametrize(
    "body, missing",
    [
        ({"title": "t", "resource_type": "link", "url": "https://example.com"}, "block_id"),
        ({"title": "t", "resource_type": "link", "block_id": "b-1"}, "url"),
    ],
)
def test_incomplete_requests_are_422_naming_the_field(login, body, missing):
    resp = login("course_manager").post("/courses/course-1/resources", json=body)
    assert resp.status_code == 422
    assert missing in resp.text


def test_swagger_marks_block_id_required():
    from main import app

    schema = app.openapi()["components"]["schemas"]["CreateCourseResourceRequest"]
    assert "block_id" in schema["required"]
