from fastapi.testclient import TestClient
from reference.app import app, store
client=TestClient(app)

def test_health(): assert client.get('/health').json()['status']=='ok'
def test_registry_separates_modules():
    data=client.get('/registry').json(); assert 'ARPA-Core' in data['supported_modules']; assert 'ARPA-Assurance' not in data['supported_modules']

def test_register_resolve_and_non_reassignable():
    r={'record_id':'test-core-1','record_type':'agent_core','schema_version':'1.0.0','issuer':'registry:reference','subject':'agentreg:test:one','issued_at':'2026-07-15T00:00:00Z','effective_from':'2026-07-15T00:00:00Z','effective_until':None,'status':'active','agent_id':'agentreg:test:one','name':'Test Agent','agent_class':'informational','registration_status':'active'}
    assert client.post('/agents',json=r).status_code==201
    assert client.get('/agents/agentreg:test:one').status_code==200
    assert client.post('/agents',json=r).status_code==409

def test_alias_conflict_is_not_silent():
    base={'record_type':'identifier-alias','schema_version':'1.0.0','issuer':'registry:reference','subject':'agentreg:test:one','issued_at':'2026-07-15T00:00:00Z','effective_from':'2026-07-15T00:00:00Z','effective_until':None,'status':'active','alias':'did:example:shared','namespace':'did','binding_type':'equivalent_subject','competence_basis':'registry-policy','alias_status':'active'}
    a=dict(base,record_id='alias-1',canonical_id='agentreg:test:one'); b=dict(base,record_id='alias-2',canonical_id='agentreg:test:two',subject='agentreg:test:two')
    client.post('/records',json=a); client.post('/records',json=b)
    assert client.get('/aliases/did:example:shared').status_code==409


def test_interoperability_declaration():
    data=client.get('/interoperability').json()
    assert data['arpa_version']=='0.9.0'
    assert data['independent_implementation'] is False
    assert 'revocation-acknowledgement' in data['supports']


def test_core_non_reassignment_across_write_routes():
    from pathlib import Path
    import json
    core=json.loads((Path(__file__).resolve().parents[2]/'examples/valid/agent-core.json').read_text())
    aid='agentreg:test:immutable'
    replacement='agentreg:test:replacement'
    core=dict(core,record_id='immutable-core',agent_id=aid,subject=aid)
    assert client.post('/agents',json=core).status_code==201
    for path,record in (
        ('/records',dict(core,agent_id=replacement,subject=replacement)),
        ('/records',dict(core,record_id='immutable-core-duplicate')),
        ('/records',dict(core,record_type='status')),
        ('/agents',dict(core,agent_id=replacement,subject=replacement)),
        ('/agents',core),
    ):
        response=client.post(path,json=record)
        assert response.status_code==409
        assert response.json()['code']=='ARPA-STATE-TRANSITION-INVALID'
    assert client.post('/records',json=dict(core,record_id='mismatched-core',subject=replacement)).status_code==422
    assert client.post('/agents',json=dict(core,record_id='noncore-agent',record_type='status')).status_code==422
    assert client.get('/records/'+core['record_id']).json()==core
    assert client.get('/agents/'+aid).json()['agent']==core
    assert client.get('/agents/'+replacement).status_code==404
    fresh=dict(core,record_id='fresh-core',agent_id=replacement,subject=replacement)
    assert client.post('/records',json=fresh).status_code==201
    assert client.get('/agents/'+replacement).json()['agent']==fresh


def test_core_registration_exclusion_across_sqlite_connections(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from reference.storage import Store, CoreRecordConflict

    database=str(tmp_path/'registry.sqlite')
    seed=Store(database)
    seed.db.close()
    barrier=Barrier(2)
    def attempt(record_id):
        store=Store(database)
        try:
            barrier.wait(timeout=5)
            store.put_record({'record_id':record_id,'record_type':'agent_core',
                              'subject':'agentreg:test:race','issued_at':'2026-07-15T00:00:00Z'})
            return 'accepted'
        except CoreRecordConflict:
            return 'conflict'
        finally:
            store.db.close()
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(attempt,('race-1','race-2')))==['accepted','conflict']
    store=Store(database)
    try:
        assert len(store.records_for_subject('agentreg:test:race'))==1
        noncore={'record_id':'metadata','record_type':'status',
                 'subject':'agentreg:test:race','issued_at':'2026-07-15T00:00:00Z'}
        store.put_record(noncore)
        store.put_record(dict(noncore,status='revoked'))
        assert store.get_record('metadata')['status']=='revoked'
    finally:
        store.db.close()
