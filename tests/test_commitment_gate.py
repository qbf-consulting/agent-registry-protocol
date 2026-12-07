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
