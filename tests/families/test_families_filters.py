import uuid
from core.supabase.client import get_supabase_client
from services.families import list_families
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

def test_list_families_filters_by_apostle_and_search():
    sb = get_supabase_client()
    run = sb.table("family_shuffle_runs").insert({
        "executed_by": "test",
        "seed": "seed-ff",
        "total_families": 2,
        "total_students_assigned": 0,
        "config": {},
        "run_type": "allocation",
    }).execute().data[0]
    ap = sb.table("apostles").insert({"label": "Apostle X", "shuffle_run_id": run["id"]}).execute().data[0]
    fam1 = sb.table("families").insert({"code": "F100", "name": "Falcons", "shuffle_run_id": run["id"], "apostle_id": ap["id"], "active": True}).execute().data[0]
    fam2 = sb.table("families").insert({"code": "F200", "name": "Tigers", "shuffle_run_id": run["id"], "active": True}).execute().data[0]

    # Filter by apostle id
    r1 = list_families(apostle_id=ap["id"], search=None)
    codes1 = [f.code for f in r1.items]
    assert "F100" in codes1 and "F200" not in codes1

    # Search over code/name
    r2 = list_families(apostle_id=None, search="tige")
    codes2 = [f.code for f in r2.items]
    assert "F200" in codes2 and "F100" not in codes2
