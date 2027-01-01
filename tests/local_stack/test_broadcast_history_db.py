"""A broadcast's result is saved on its history row (migration 20261224000014)."""

from __future__ import annotations

import uuid

import pytest

from services.notifications.broadcast.service import BroadcastService


@pytest.fixture
def admin_id(local_db):
    user = local_db.auth.admin.create_user(
        {"email": f"seam3-{uuid.uuid4().hex[:8]}@example.test", "password": uuid.uuid4().hex, "email_confirm": True}
    ).user
    yield user.id
    local_db.auth.admin.delete_user(user.id)  # deletes the history row with it


def test_the_result_is_saved(local_db, admin_id):
    row = local_db.table("broadcast_history").insert(
        {"title": "t", "message": "m", "target_type": "students", "target_count": 3, "status": "sending",
         "created_by": admin_id}
    ).execute().data[0]

    service = BroadcastService.__new__(BroadcastService)
    service.supabase = local_db
    service._update_broadcast_record(row["id"], 2, 1, "completed")

    saved = local_db.table("broadcast_history").select("*").eq("id", row["id"]).execute().data[0]
    assert (saved["status"], saved["sent_count"], saved["failed_count"]) == ("completed", 2, 1)
    assert saved["completed_at"]
