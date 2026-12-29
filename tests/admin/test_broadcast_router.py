from fastapi.testclient import TestClient

from main import app
from security.authz import UserContext, get_current_user
import routers.admin.broadcast.broadcast_router as broadcast_router_module
from schemas.notification import BroadcastStats


def test_broadcast_uses_user_context_and_admin_prefix(monkeypatch):
    seen = {}
    expected = BroadcastStats(
        total_broadcasts=0,
        total_recipients=0,
        success_rate=0.0,
        recent_broadcasts=[],
        channel_usage={},
        priority_distribution={},
    )

    def fake_stats(admin_user_id):
        seen["admin_user_id"] = admin_user_id
        return expected

    monkeypatch.setattr(broadcast_router_module.broadcast_service, "get_broadcast_stats", fake_stats)
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="admin-1", role="admin")
    try:
        client = TestClient(app)
        resp = client.get("/admin/broadcast/stats")
        assert resp.status_code == 200, resp.text
        assert seen["admin_user_id"] == "admin-1"
        assert "/admin/admin/broadcast/stats" not in app.openapi()["paths"]
    finally:
        app.dependency_overrides.pop(get_current_user, None)
