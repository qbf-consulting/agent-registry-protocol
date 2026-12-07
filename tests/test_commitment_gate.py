import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import copy
from concurrent.futures import ThreadPoolExecutor
import pytest
from commitment_proofs import ProofRejected
from commitment_gate import admit, observe
from run_verifiable_commitment import fixture, NOW, run


def setup(tmp_path):
    a, g, p, s, d, t, sign = fixture()
    db = tmp_path/'ledger.sqlite'
    def call(**kwargs):
        return admit(a, g, p, d, t, lambda:s, db, now=kwargs.pop('now',NOW), **kwargs)
    return a, g, p, s, d, t, sign, db, call


def test_effect_retry_and_concurrent_duplicates(tmp_path):
    a,g,p,s,d,t,sign,db,call = setup(tmp_path)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _:call(), range(2)))
    assert sorted(r['result'] for r in results) == ['committed','retry']
    assert observe(db, a['transaction']) == a


@pytest.mark.parametrize('mutation', ['approval-substitution','revoked','stale','future','narrowed','conditions','unsigned','expired','wrong-policy','forged','wrong-task'])
def test_refusal_no_effect(tmp_path, mutation):
    a,g,p,s,d,t,sign,db,call = setup(tmp_path)
    if mutation == 'approval-substitution': a['amount'] += 1
    if mutation == 'wrong-task': a['task'] = 'other'
    if mutation == 'revoked':
        s['state']='revoked'; sign(s,'sandbox:status','security_suspension')
    if mutation == 'stale':
        s['observed_at']=NOW-121; sign(s,'sandbox:status','security_suspension')
    if mutation == 'future':
        s['observed_at']=NOW+1; sign(s,'sandbox:status','security_suspension')
    if mutation == 'narrowed':
        g['limits']['per_transaction']=50000; sign(g,'sandbox:buyer','delegation_issuance')
    if mutation == 'conditions':
        d['conditions']=['unchecked']; sign(d,'sandbox:evaluator','receipt_signing')
    if mutation == 'unsigned': d.pop('proof')
    if mutation == 'expired':
        with pytest.raises(ProofRejected): call(now=NOW+300)
        return
    if mutation == 'wrong-policy':
        d['evaluated_policy_version']='other'; sign(d,'sandbox:evaluator','receipt_signing')
    if mutation == 'forged': d['proof']['value']='AAAA'
    with pytest.raises((ProofRejected, KeyError)): call()
    if db.exists(): assert observe(db, a['transaction']) is None


def test_rollback(tmp_path):
    a,g,p,s,d,t,sign,db,call = setup(tmp_path)
    with pytest.raises(RuntimeError): call(fail=True)
    assert observe(db, a['transaction']) is None
    assert call()['result']=='committed'


def test_cli_pack(tmp_path):
    run(tmp_path/'pack')
    assert (tmp_path/'pack'/'execution.json').exists()


@pytest.mark.parametrize('mutation', ['output','task','effect','no-effect','result','runtime','artifacts'])
def test_execution_evidence_against_ledger(tmp_path, mutation):
    import json
    import sqlite3
    from commitment_gate import verify_execution
    from commitment_proofs import load
    output=tmp_path/'pack'
    run(output)
    read=lambda name: load((output/(name+'.json')).read_bytes())
    receipt, action, decision, anchors = (read(n) for n in ['execution','action','decision','trust'])
    assert verify_execution(receipt,action,decision,anchors,output/'ledger.sqlite',now=NOW)
    if mutation == 'effect':
        with sqlite3.connect(output/'ledger.sqlite') as db:
            db.execute('UPDATE effects SET action=?', ('{}',))
    elif mutation == 'no-effect':
        with sqlite3.connect(output/'ledger.sqlite') as db: db.execute('DELETE FROM effects')
    else:
        fields={'output':('output_digest','sha256:'+'0'*64),'task':('task_id','other'),'result':('result','failure'),'runtime':('runtime_id','other'),'artifacts':('artifact_digests',[])}
        field,value=fields[mutation]; receipt[field]=value
        # Competent local signer authenticates the wrong claim: semantics must reject.
        *_, replacement_anchors, sign = fixture()
        sign(receipt, 'sandbox:executor', 'receipt_signing')
        anchors.update(replacement_anchors)
    with pytest.raises(ProofRejected): verify_execution(receipt,action,decision,anchors,output/'ledger.sqlite',now=NOW)


def test_audit_disclosure_scope_credential_and_exclusive_expiry(tmp_path):
    import hashlib
    from commitment_gate import disclose
    a,g,p,s,d,t,sign,db,call = setup(tmp_path)
    call()
    policy={'credential_sha256':hashlib.sha256(b'test-capability').hexdigest(), 'valid_from':NOW, 'valid_until':NOW+60, 'transactions':[a['transaction']]}
    assert disclose(db,a['transaction'],'test-capability',policy,now=NOW)==a
    for txn, credential, now in [(a['transaction'],'wrong',NOW),('other','test-capability',NOW),(a['transaction'],'test-capability',NOW+60),(a['transaction'],'test-capability',NOW-1)]:
        with pytest.raises(ProofRejected): disclose(db,txn,credential,policy,now=now)


@pytest.mark.parametrize('field,value', [('derives_from','other'),('constraints',['unfulfilled']),('critical',['unknown'])])
def test_signed_unsupported_authority_cannot_allow(tmp_path, field, value):
    a,g,p,s,d,t,sign,db,call = setup(tmp_path)
    g[field]=value
    sign(g,'sandbox:buyer','delegation_issuance')
    with pytest.raises(ProofRejected): call()
    assert not db.exists()


def test_authorized_changed_action_cannot_reuse_transaction(tmp_path):
    from commitment_gate import digest
    a,g,p,s,d,t,sign,db,call = setup(tmp_path)
    original=copy.deepcopy(a)
    call()
    a['amount']+=1
    p['request_digest']=digest(a)
    sign(p,'sandbox:approver','governance_decision')
    d['request_digest']=digest(a)
    d['approval_digest']=digest(p)
    sign(d,'sandbox:evaluator','receipt_signing')
    with pytest.raises(ProofRejected, match='idempotency conflict'): call()
    assert observe(db, a['transaction']) == original


@pytest.mark.parametrize('field,value', [('amount',90001),('currency','USD'),('counterparty','sandbox:other'),('resource','opportunity:43')])
def test_material_action_substitution(tmp_path, field, value):
    a,g,p,s,d,t,sign,db,call=setup(tmp_path)
    a[field]=value
    with pytest.raises(ProofRejected): call()
    assert not db.exists()


@pytest.mark.parametrize('record', ['decision','approval','status'])
def test_signed_unsupported_record_extension(tmp_path, record):
    a,g,p,s,d,t,sign,db,call=setup(tmp_path)
    value,issuer,purpose={'decision':(d,'sandbox:evaluator','receipt_signing'),'approval':(p,'sandbox:approver','governance_decision'),'status':(s,'sandbox:status','security_suspension')}[record]
    value['critical']=['unknown']
    sign(value,issuer,purpose)
    with pytest.raises(ProofRejected): call()
    if db.exists(): assert observe(db,a['transaction']) is None


def test_unavailable_status_cannot_commit(tmp_path):
    a,g,p,s,d,t,sign,db,call=setup(tmp_path)
    with pytest.raises(ProofRejected): admit(a,g,p,d,t,lambda:None,db,now=NOW)
    assert observe(db,a['transaction']) is None
