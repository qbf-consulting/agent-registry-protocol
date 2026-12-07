"""Generate disposable test material and execute a real local ledger mutation."""
import argparse
import base64
import json
import subprocess
from copy import deepcopy
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from commitment_proofs import SUITE, canonical, signed_bytes, utc, verify
from commitment_gate import ROOT, admit, digest, observe, schema, verify_execution

NOW = 1796083200


def fixture():
    anchors, keys = {}, {}
    def sign(record, issuer, purpose):
        method = issuer + '#test-key'
        if method not in keys:
            keys[method] = Ed25519PrivateKey.generate()
        key = keys[method]
        anchors[method] = {'public_key': base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode(),
                           'issuer': issuer, 'purpose': purpose, 'subject': record['subject'],
                           'valid_from': NOW-100, 'valid_until': NOW+1000, 'revoked': False}
        record['issuer'] = issuer
        record['proof'] = {'type': SUITE, 'verification_method': method, 'purpose': purpose,
                           'created': utc(NOW), 'expires': utc(NOW+300), 'value': ''}
        record['proof']['value'] = base64.b64encode(key.sign(signed_bytes(record))).decode()
        return record
    action = {'transaction': 'sandbox-txn-1', 'task': 'sandbox-task-1', 'principal': 'sandbox:buyer',
              'agent': 'agentreg:sandbox.example:buyer', 'counterparty': 'sandbox:supplier',
              'action': 'procurement.commit', 'resource': 'opportunity:42', 'amount': 90000, 'currency': 'INR', 'policy': 'sandbox-1'}
    authority = json.loads((ROOT/'examples/valid/authority-envelope.json').read_text())
    authority.update(record_id='sandbox-authority', subject={'principal': action['principal'], 'agent': action['agent']},
                     issued_at=utc(NOW), effective_from=utc(NOW), effective_until=utc(NOW+300),
                     action_classes=[action['action']], resource_scope=[action['resource']],
                     purpose_scope=['sandbox-procurement'], jurisdiction_scope=['IN'],
                     limits={'currency': 'INR', 'per_transaction': 100000}, required_approvals=[], prohibitions=[])
    sign(authority, 'sandbox:buyer', 'delegation_issuance')
    approval = sign({'record_id': 'sandbox-approval', 'subject': action['agent'], 'request_digest': digest(action), 'policy': action['policy']}, 'sandbox:approver', 'governance_decision')
    status = sign({'record_id': 'sandbox-status', 'subject': authority['record_id'], 'observed_at': NOW, 'state': 'active', 'authority_digest': digest(authority)}, 'sandbox:status', 'security_suspension')
    decision = json.loads((ROOT/'examples/valid/decision-receipt.json').read_text())
    decision.update(record_id='sandbox-decision', subject=action['agent'], issued_at=utc(NOW), effective_from=utc(NOW), effective_until=utc(NOW+300),
                    decision='allow', conditions=[], request_digest=digest(action), evaluated_authority_records=[authority['record_id']], evaluated_status_records=[status['record_id']],
                    evaluated_policy_version=action['policy'], evaluation_time=utc(NOW), evaluator_identity='sandbox:evaluator',
                    authority_digest=digest(authority), approval_digest=digest(approval), status_digest=digest(status),
                    freshness_metadata={'max_status_age_seconds':120, 'observed_at':utc(NOW)})
    sign(decision, 'sandbox:evaluator', 'receipt_signing')
    return action, authority, approval, status, decision, anchors, sign


def run(output):
    output.mkdir(parents=True, exist_ok=False)
    action, authority, approval, status, decision, anchors, sign = fixture()
    database = output/'ledger.sqlite'
    outcome = admit(action, authority, approval, decision, anchors, lambda:status, database, now=NOW)
    effect = observe(database, action['transaction'])
    assert effect == action
    receipt = json.loads((ROOT/'examples/valid/execution-receipt.json').read_text())
    receipt.update(record_id='sandbox-execution', subject=action['agent'], issued_at=utc(NOW), effective_from=utc(NOW), effective_until=utc(NOW+300),
                   runtime_id='sandbox:executor', deployment_id='sandbox:deployment', agent_version='sandbox-1', task_id=action['task'], agent_id=action['agent'], principal=action['principal'], beneficiary=action['counterparty'],
                   authority_envelope_id=authority['record_id'], authority_decision_receipt=decision['record_id'], policy_version=action['policy'],
                   action_class=action['action'], resource=action['resource'], purpose='sandbox-procurement', input_digest=digest(action), output_digest=digest(effect),
                   start_time=utc(NOW), completion_time=utc(NOW), side_effects=[action['transaction']], artifact_digests=[digest(effect)],
                   approvals_obtained=[approval['record_id']], tool_and_service_references=[], downstream_delegations=[])
    for key in list(receipt):
        if key.startswith('interaction_'): del receipt[key]
    sign(receipt, 'sandbox:executor', 'receipt_signing')
    schema(receipt, 'execution-receipt')
    verify(receipt, anchors, purpose='receipt_signing', subject=action['agent'], now=NOW)
    verify_execution(receipt, action, decision, anchors, database, now=NOW)
    records = {'action': action, 'authority':authority, 'approval':approval, 'status':status, 'decision':decision, 'execution':receipt, 'effect':effect, 'trust':anchors}
    for name, value in records.items():
        (output/(name+'.json')).write_bytes(canonical(value))
    manifest = {'source_revision':subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip(),
                'checks':{'canonical_record_schemas':'passed', 'local_admission':'passed', 'actual_ledger_effect':'observed', 'signed_execution_against_ledger':'passed', 'independent_operation':'not performed', 'institutional_authority':'not established'},
                'working_tree_dirty':bool(subprocess.check_output(['git','status','--porcelain'], cwd=ROOT, text=True)),
                'time':NOW, 'files':{name+'.json':digest(value) for name,value in records.items()}, 'outcome':outcome,
                'limitations':['Synthetic local authority and status', 'Fresh random test keys; no private key persisted', 'Unilateral sandbox only', 'No independent operator or real institutional competence', 'No crash-safe receipt delivery or remote revocation guarantee', 'Local disclosure helper only; no storage deletion/retention guarantee']}
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
