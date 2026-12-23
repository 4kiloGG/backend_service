"""Real Postgres rollback and HTTP allocation against a disposable local stack."""

from contextlib import contextmanager
from uuid import uuid4

import pytest
from postgrest.exceptions import APIError

from services.families import allocation, core


def read_rows(query):
    result = []
    page_size = 100
    query = query.order('id')
    while True:
        page = query.range(len(result), len(result) + page_size - 1).execute().data
        result.extend(page)
        if len(page) < page_size:
            return result


@pytest.fixture
def allocation_data(local_db, monkeypatch):
    with allocation_case(local_db, monkeypatch) as data:
        yield data


@contextmanager
def allocation_case(db, monkeypatch):
    previous_assignments = read_rows(db.table('families').select('id,apostle_id').eq('active', True))
    token = uuid4().hex
    students = db.table('students').insert([
        {'user_id': str(uuid4()), 'role': role, 'department': 'Allocation test'}
        for role in ['admin', 'student', 'student', 'student', 'student', 'student']
    ]).execute().data
    apostle = db.table('apostles').insert({
        'student_id': students[1]['id'], 'label': 'Original apostle',
    }).execute().data[0]
    family = db.table('families').insert({
        'code': f'SEAM3-{token}', 'apostle_id': apostle['id'],
    }).execute().data[0]
    monkeypatch.setattr(allocation, 'get_supabase_client', lambda: db)
    monkeypatch.setattr(core, 'get_supabase_client', lambda: db)
    try:
        yield db, students, family, token
    finally:
        owned = allocation_snapshot(db, students, family, token)
        restore_apostle_assignments(db, previous_assignments, owned['apostles'])
        for table in ('families', 'apostles', 'family_shuffle_runs'):
            for row in owned[table]:
                db.table(table).delete().eq('id', row['id']).execute()
        db.table('students').delete().in_('id', [s['id'] for s in students]).execute()


def restore_apostle_assignments(db, previous_assignments, test_apostles):
    test_apostle_ids = [apostle['id'] for apostle in test_apostles]
    if not test_apostle_ids:
        return
    for family in previous_assignments:
        # Restore only assignments still owned by this test, preserving later edits.
        db.table('families').update({'apostle_id': family['apostle_id']}).eq(
            'id', family['id'],
        ).in_('apostle_id', test_apostle_ids).execute()


def allocation_snapshot(db, students, family, token):
    student_ids = [student['id'] for student in students]
    runs = read_rows(db.table('family_shuffle_runs').select('*').eq('seed', token))
    run_ids = [row['id'] for row in runs]
    families = read_rows(db.table('families').select('*').eq('id', family['id']))
    if run_ids:
        families.extend(read_rows(db.table('families').select('*').in_('shuffle_run_id', run_ids)))
    family_ids = [row['id'] for row in families]
    members = read_rows(db.table('family_members').select('*').in_('student_id', student_ids))
    if family_ids:
        members.extend(read_rows(db.table('family_members').select('*').in_('family_id', family_ids)))
    members_by_id = {row['id']: row for row in members}
    return {
        'family_shuffle_runs': runs,
        'apostles': read_rows(db.table('apostles').select('*').in_('student_id', student_ids)),
        'families': sorted(families, key=lambda row: row['id']),
        'family_members': sorted(members_by_id.values(), key=lambda row: row['id']),
    }


def rpc_payload(students, family, token):
    return {
        'p_run': {
            'executed_by': students[0]['user_id'], 'seed': token,
            'total_families': 3, 'total_students_assigned': 2,
            'config': {'replace_apostles': True, 'allow_new_families': True},
        },
        'p_apostle_ids': [students[2]['id']],
        'p_families': [
            {'code': family['code'], 'existing_family_id': family['id'], 'new_family': False,
             'apostle_id': students[2]['id'], 'added_freshmen_ids': [students[3]['id']]},
            {'code': f'SEAM3-NEW-{token}', 'new_family': True,
             'apostle_id': students[2]['id'], 'mother_id': students[4]['id'],
             'father_id': students[5]['id'], 'added_freshmen_ids': []},
            {'code': f'SEAM3-LAST-{token}', 'new_family': True,
             'apostle_id': students[2]['id'], 'added_freshmen_ids': [str(uuid4())]},
        ],
    }


def test_late_member_failure_rolls_back_every_write_and_apostle_update(allocation_data):
    db, students, family, token = allocation_data
    before = allocation_snapshot(db, students, family, token)
    # A missing student fails after the run, apostle, existing-family update,
    # new families, and valid memberships have already been written.
    with pytest.raises(APIError) as caught:
        db.rpc('commit_family_allocation', rpc_payload(students, family, token)).execute()
    assert caught.value.code == '23503'
    assert allocation_snapshot(db, students, family, token) == before


def test_successful_rpc_commits_every_write(allocation_data):
    db, students, family, token = allocation_data
    payload = rpc_payload(students, family, token)
    payload['p_families'][-1]['added_freshmen_ids'] = [students[1]['id']]
    result = db.rpc('commit_family_allocation', payload).execute().data
    assert result['families_created'] == 2
    assert result['freshmen_assigned'] == 2
    run_id = result['run_id']
    run = db.table('family_shuffle_runs').select('*').eq('id', run_id).single().execute().data
    assert run['run_type'] == 'allocation'
    assert run['executed_by'] == students[0]['user_id']
    apostles = db.table('apostles').select('*').eq('shuffle_run_id', run_id).execute().data
    assert len(apostles) == 1
    families = db.table('families').select('*').eq('shuffle_run_id', run_id).execute().data
    assert len(families) == 2
    updated = db.table('families').select('*').eq('id', family['id']).single().execute().data
    assert all(f['apostle_id'] == apostles[0]['id'] for f in families + [updated])
    members = db.table('family_members').select('*').in_(
        'family_id', [f['id'] for f in families] + [family['id']],
    ).execute().data
    assert sorted(m['role'] for m in members) == ['father', 'member', 'member', 'mother']
    assert all(m['assignment_source'] == 'allocation' for m in members)


@pytest.mark.parametrize('replace_apostles', [True, False])
def test_http_commit_keeps_its_response_and_existing_apostles_when_requested(
    allocation_data, login, replace_apostles, clock,
):
    db, students, family, token = allocation_data
    body = dict(freshmen_ids=[students[3]['id']], mother_ids=[students[4]['id']],
                father_ids=[students[5]['id']], apostle_ids=[students[2]['id']],
                seed=token, replace_apostles=replace_apostles)
    client = login('admin', students[0]['user_id'])
    preview = client.post('/families/allocation/preview', json=body)
    assert preview.status_code == 200, preview.text
    response = client.post('/families/allocation/commit', json=dict(
        body, accepted_preview_hash=preview.json()['hash'],
    ))
    assert response.status_code == 200, response.text
    result = response.json()
    assert set(result) == {'run_id', 'families_created', 'freshmen_assigned'}
    assert result['families_created'] == 1
    assert result['freshmen_assigned'] == 1
    updated = db.table('families').select('*').eq('id', family['id']).single().execute().data
    if replace_apostles:
        assert updated['apostle_id'] != family['apostle_id']
    else:
        assert updated['apostle_id'] == family['apostle_id']
        assert not db.table('apostles').select('*').eq('shuffle_run_id', result['run_id']).execute().data


def test_http_late_failure_leaves_no_partial_allocation(allocation_data, login, monkeypatch):
    db, students, family, token = allocation_data
    client = login('admin', students[0]['user_id'])
    body = dict(freshmen_ids=[students[3]['id']], mother_ids=[students[4]['id']],
                father_ids=[students[5]['id']], apostle_ids=[students[2]['id']], seed=token)
    preview = client.post('/families/allocation/preview', json=body).json()
    original_preview = allocation.preview_allocation

    def stale_student(request):
        result = original_preview(request)
        # Simulate a profile disappearing between validation and the member insert.
        result.families_preview[-1].added_freshmen_ids.append(str(uuid4()))
        return result

    monkeypatch.setattr(allocation, 'preview_allocation', stale_student)
    before = allocation_snapshot(db, students, family, token)
    response = client.post('/families/allocation/commit', json=dict(
        body, accepted_preview_hash=preview['hash'],
    ))
    assert response.status_code == 500
    assert allocation_snapshot(db, students, family, token) == before
    assert response.json()['error']['message'] == 'allocation_commit_failed'


@contextmanager
def unrelated_family(db, has_apostle=True):
    student = db.table('students').insert({
        'user_id': str(uuid4()), 'role': 'student', 'department': 'Isolation sentinel',
    }).execute().data[0]
    apostle = db.table('apostles').insert({
        'student_id': student['id'], 'label': 'Unrelated apostle',
    }).execute().data[0]
    family = db.table('families').insert({
        'code': f'SENTINEL-{uuid4().hex}',
        'apostle_id': apostle['id'] if has_apostle else None,
    }).execute().data[0]
    db.table('family_members').insert({
        'family_id': family['id'], 'student_id': student['id'],
        'role': 'member', 'assignment_source': 'post_shuffle',
    }).execute()
    try:
        yield student, apostle, family
    finally:
        db.table('families').delete().eq('id', family['id']).execute()
        db.table('apostles').delete().eq('id', apostle['id']).execute()
        db.table('students').delete().eq('id', student['id']).execute()


def unrelated_snapshot(db, student, apostle, family):
    return {
        'students': db.table('students').select('*').eq('id', student['id']).execute().data,
        'apostles': db.table('apostles').select('*').eq('id', apostle['id']).execute().data,
        'families': db.table('families').select('*').eq('id', family['id']).execute().data,
        'members': db.table('family_members').select('*').eq('family_id', family['id']).execute().data,
    }


@pytest.mark.parametrize('replace_apostles, has_apostle', [(True, True), (False, True), (True, False)])
def test_http_allocation_preserves_unrelated_records_after_teardown(
    local_db, monkeypatch, login, clock, replace_apostles, has_apostle,
):
    with unrelated_family(local_db, has_apostle) as sentinel:
        before = unrelated_snapshot(local_db, *sentinel)
        with allocation_case(local_db, monkeypatch) as (db, students, family, token):
            body = dict(freshmen_ids=[students[3]['id']], mother_ids=[students[4]['id']],
                        father_ids=[students[5]['id']], apostle_ids=[students[2]['id']],
                        seed=token, replace_apostles=replace_apostles)
            client = login('admin', students[0]['user_id'])
            preview = client.post('/families/allocation/preview', json=body)
            assert preview.status_code == 200, preview.text
            committed = client.post('/families/allocation/commit', json=dict(
                body, accepted_preview_hash=preview.json()['hash'],
            ))
            assert committed.status_code == 200, committed.text
        assert unrelated_snapshot(local_db, *sentinel) == before


def test_rpc_places_a_student_who_left_back_into_the_same_family(allocation_data):
    db, students, family, token = allocation_data
    returning = students[3]['id']
    db.table('family_members').insert({
        'family_id': family['id'], 'student_id': returning, 'role': 'member',
        'assignment_source': 'allocation', 'left_at': '2026-01-01T00:00:00+00:00',
    }).execute()
    payload = rpc_payload(students, family, token)
    payload['p_run']['config']['replace_apostles'] = False
    payload['p_families'] = payload['p_families'][:1]
    db.rpc('commit_family_allocation', payload).execute()
    rows = db.table('family_members').select('left_at').eq('family_id', family['id']).eq(
        'student_id', returning,
    ).execute().data
    assert sorted(r['left_at'] is None for r in rows) == [False, True]
