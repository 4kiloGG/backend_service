from main import app


def test_openapi_declares_bearer_security():
    schema = app.openapi()
    schemes = schema.get("components", {}).get("securitySchemes", {})
    assert any(v.get("scheme", "").lower() == "bearer" for v in schemes.values()), schemes

    paths = schema.get("paths", {})
    assert paths["/profile/me"]["get"].get("security"), "/profile/me must be protected in OpenAPI"
    assert paths["/notifications/poll"]["get"].get("security"), "/notifications/poll must be protected in OpenAPI"
    assert paths["/push/test"]["post"].get("security"), "/push/test must be protected in OpenAPI"
