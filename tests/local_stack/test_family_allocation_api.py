"""Allocation's HTTP contract; PostgreSQL atomicity is covered in the DB tests."""

from types import SimpleNamespace

import pytest
from postgrest.exceptions import APIError

from services.families import allocation


@pytest.fixture
def allocation_db(fake_db, monkeypatch):
    db = fake_db(allocation, 'services.families.core', tables={
        'families': [], 'family_members': [],
        'students': [{'id': sid} for sid in ['mother', 'father', 'freshman', 'apostle']],
    })
    calls = []

    def rpc(name, params):
        calls.append((name, params))
        return SimpleNamespace(execute=lambda: SimpleNamespace(data={
            'run_id': 'run-id', 'families_created': 1, 'freshmen_assigned': 1,
        }))

    monkeypatch.setattr(db, 'rpc', rpc, raising=False)
    return db, calls


def request_body():
    return dict(freshmen_ids=['freshman'], mother_ids=['mother'], father_ids=['father'],
                apostle_ids=['apostle'], seed='allocation-test')


def commit_body(client):
    body = request_body()
    preview = client.post('/families/allocation/preview', json=body)
    assert preview.status_code == 200, preview.text
    return dict(body, accepted_preview_hash=preview.json()['hash'])


def test_commit_preserves_response_and_sends_all_writes_in_one_rpc(allocation_db, login, clock):
    db, calls = allocation_db
    client = login('admin')
    response = client.post('/families/allocation/commit', json=commit_body(client))
    assert response.status_code == 200, response.text
    assert response.json() == {'run_id': 'run-id', 'families_created': 1, 'freshmen_assigned': 1}
    assert len(calls) == 1
    name, params = calls[0]
    assert name == 'commit_family_allocation'
    assert params['p_run']['executed_by'] == 'u-admin'
    assert params['p_run']['run_type'] == 'allocation'
    assert params['p_apostle_ids'] == ['apostle']
    family = params['p_families'][0]
    assert family['mother_id'] == 'mother'
    assert family['father_id'] == 'father'
    assert family['added_freshmen_ids'] == ['freshman']
    assert family['apostle_id'] == 'apostle'
    for table in ['family_shuffle_runs', 'families', 'apostles', 'family_members']:
        assert not db.tables.get(table)


def test_stale_preview_performs_no_writes(allocation_db, login):
    db, calls = allocation_db
    body = dict(request_body(), accepted_preview_hash='stale')
    assert login('admin').post('/families/allocation/commit', json=body).status_code == 400
    assert not calls
    assert not db.tables.get('family_shuffle_runs')


def test_student_cannot_commit(allocation_db, login):
    _, calls = allocation_db
    response = login('student').post('/families/allocation/commit',
                                     json=dict(request_body(), accepted_preview_hash='irrelevant'))
    assert response.status_code == 403
    assert not calls


def test_rpc_failure_uses_the_error_envelope(allocation_db, login, monkeypatch):
    db, _ = allocation_db
    client = login('admin')
    body = commit_body(client)

    def fail(*args, **kwargs):
        raise APIError({'code': '23503', 'message': 'foreign key violation', 'details': '', 'hint': ''})

    monkeypatch.setattr(db, 'rpc', fail)
    response = client.post('/families/allocation/commit', json=body)
    assert response.status_code == 500
    assert response.json()['error']['message'] == 'allocation_commit_failed'
    assert response.json()['request_id']
    assert not db.tables.get('family_shuffle_runs')
