# from services.families import _build_family_shells, _group_students, _distribute_students, _preview
# from schemas.family import ShufflePreviewRequest

# def test_distribution_balances_basic():
#     mothers = ["m1","m2"]
#     fathers = ["f1","f2"]
#     shells = _build_family_shells(mothers, fathers, existing_count=0)
#     # create 20 students across 2 depts evenly
#     pool = []
#     for i in range(20):
#         pool.append({"id": f"s{i}", "department": "deptA" if i%2==0 else "deptB", "academic_year": "Y1"})
#     buckets = _group_students(pool)
#     _distribute_students(shells, buckets, seed="testseed")
#     sizes = [len(s["members"]) + (1 if s.get("mother_id") else 0) + (1 if s.get("father_id") else 0) for s in shells]
#     # Expect near-even distribution
#     assert max(sizes) - min(sizes) <= 1

# def test_preview_member_ids_deterministic(monkeypatch):
#     # Monkeypatch student pool to avoid external DB dependency
#     fake_pool = [
#         {"id": f"s{i}", "department": "D", "academic_year": "Y"} for i in range(10)
#     ]
#     from services import families as fam_mod
#     monkeypatch.setattr(fam_mod, '_fetch_students_pool', lambda exclude: fake_pool)
#     monkeypatch.setattr(fam_mod, '_get_existing_families_count', lambda: 0)
#     req = ShufflePreviewRequest(mother_ids=["m1"], father_ids=["f1"], apostle_ids=[], seed="seed1")
#     p1 = _preview(req)
#     p2 = _preview(req)
#     fam1 = sorted(p1.families_preview[0].member_ids)
#     fam2 = sorted(p2.families_preview[0].member_ids)
#     assert fam1 == fam2
