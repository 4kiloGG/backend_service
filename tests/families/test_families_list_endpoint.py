from fastapi.testclient import TestClient
from main import app
from core.supabase.client import get_supabase_client
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

client = TestClient(app)

def _admin():
    return {"Authorization": "Bearer tok-admin"}

def test_families_endpoint_search_and_filter():
    sb = get_supabase_client()
    run = sb.table("family_shuffle_runs").insert({
        "executed_by": "test",
        "seed": "seed-endp",
        "total_families": 2,
        "total_students_assigned": 0,
        "config": {},
        "run_type": "allocation",
    }).execute().data[0]
    ap = sb.table("apostles").insert({"label": "Ap Z", "shuffle_run_id": run["id"]}).execute().data[0]
    sb.table("families").upsert([
        {"code": "FX01", "name": "Foxes", "shuffle_run_id": run["id"], "apostle_id": ap["id"], "active": True},
        {"code": "BR02", "name": "Bears", "shuffle_run_id": run["id"], "active": True},
    ]).execute()

    r1 = client.get(f"/families?search=bea", headers=_admin())
    assert r1.status_code == 200, r1.text
    items = r1.json()["items"]
    codes = [i["code"] for i in items]
    assert "BR02" in codes and "FX01" not in codes

    r2 = client.get(f"/families?apostle_id={ap['id']}", headers=_admin())
    assert r2.status_code == 200, r2.text
    codes2 = [i["code"] for i in r2.json()["items"]]
    assert "FX01" in codes2 and "BR02" not in codes2
