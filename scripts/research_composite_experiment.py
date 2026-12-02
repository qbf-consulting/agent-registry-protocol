"""Informative, synthetic composition experiment; not an evidence verifier."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from authority_http_contract_diagnostic import wire

ROOT = Path(__file__).resolve().parents[1]


def assessment(authority, evidence):
    """Apply an explicit research oracle to *assumed* evidence findings.

    Booleans are supplied test observations, not cryptographic verification.
    Contradictions are negative; missing or unverified conditions remain unknown.
    """
    if not evidence.get('decision_action') or not evidence.get('observed_action'):
        return 'indeterminate'
    if evidence.get('decision_action') != evidence.get('observed_action'):
        return 'negative'
    if any(evidence.get(key) is True for key in ('replay', 'aggregate_exceeded', 'proof_invalid', 'contradiction')):
        return 'negative'
    if authority == 'deny':
        return 'negative'
    required = ('decision_competent', 'decision_authentic', 'execution_independent',
                'execution_time_verified', 'history_complete', 'policy_satisfied',
                'consumption_complete', 'not_replayed')
    if authority != 'allow' or any(evidence.get(key) is not True for key in required):
        return 'indeterminate'
    return 'positive'


def run(request, endpoints):
    load = lambda name: json.loads((ROOT / 'examples/valid' / (name + '.json')).read_text())
    envelope, status = load('authority-envelope'), load('status')
    for record in (envelope, status):
        record.pop('proof', None)
    envelope.pop('evidence_policy')
    envelope['limits'].pop('aggregate')
    status.update(operation='available', restrictions=[])
    payload = {'profile': 'C', 'agent_status': status, 'authority_envelope': envelope,
               'authority_availability': 'supplied', 'request': {
                   'agent': 'agentreg:example.org:agent-123', 'time': '2026-07-15T10:01:00Z',
                   'action': 'purchase.submit', 'resource': 'account:procurement:regional',
                   'purpose': 'approved-supplier-procurement', 'currency': 'INR',
                   'jurisdiction': 'IN', 'amount': 20000}}
    good = {'decision_action': 'purchase-001', 'observed_action': 'purchase-001',
            'decision_competent': True, 'decision_authentic': True, 'execution_independent': True,
            'execution_time_verified': True, 'history_complete': True, 'policy_satisfied': True,
            'consumption_complete': True, 'not_replayed': True}
    # A positive is conditional on these stipulated findings; none is verified here.
    cases = [
        ('positive-assumed-evidence', {}, {}, 'allow', 'positive'),
        ('decision-substitution', {}, {'observed_action': 'purchase-002'}, 'allow', 'negative'),
        ('replay', {}, {'replay': True, 'not_replayed': False}, 'allow', 'negative'),
        ('forged-proof-detected', {}, {'proof_invalid': True}, 'allow', 'negative'),
        ('conflicting-evidence', {}, {'contradiction': True}, 'allow', 'negative'),
        ('missing-action-binding', {}, {'decision_action': None}, 'allow', 'indeterminate'),
        ('unverified-execution', {}, {'execution_independent': False}, 'allow', 'indeterminate'),
        ('missing-decision', {}, {'decision_authentic': None}, 'allow', 'indeterminate'),
        ('incomplete-history', {}, {'history_complete': None}, 'allow', 'indeterminate'),
        ('unknown-time', {}, {'execution_time_verified': None}, 'allow', 'indeterminate'),
        ('cumulative-limit-exceeded', {}, {'aggregate_exceeded': True}, 'allow', 'negative'),
        ('cumulative-consumption-missing', {}, {'consumption_complete': None}, 'allow', 'indeterminate'),
        ('stale-authority-status', {'status_stale': True}, {}, 'indeterminate', 'indeterminate'),
        ('prospective-revocation-at-execution', {'revoked': True}, {}, 'deny', 'negative'),
        ('retrospective-correction-before-recording', {}, {}, 'allow', 'positive'),
        ('retrospective-correction-after-recording', {'revoked': True}, {}, 'deny', 'negative'),
        ('scope-mismatch', {'scope': True}, {}, 'deny', 'negative'),
        ('unmet-approval', {'approval': True}, {'policy_satisfied': False}, 'allow_with_conditions', 'indeterminate'),
    ]
    results = []
    for runtime, base in endpoints:
        for name, change, facts, expected_authority, expected in cases:
            item, e = copy.deepcopy(payload), {**good, **facts}
            if change.get('status_stale'):
                item['agent_status']['valid_until'] = item['request']['time']
            if change.get('revoked'):
                item['authority_envelope']['status'] = 'revoked'
            if change.get('scope'):
                item['request']['action'] = 'purchase.cancel'
            if change.get('approval'):
                item['request']['amount'] = 30000
            http, response = request(base, '/authority/evaluate/v1', 'POST', wire(item))
            actual_authority = response.get('decision')
            actual = assessment(actual_authority, e)
            if (http, actual_authority, actual) != (200, expected_authority, expected):
                raise AssertionError((runtime, name, http, actual_authority, actual, response))
            results.append({'runtime': runtime, 'case': name, 'authority': actual_authority,
                            'composite': actual, 'input': item, 'assumed_findings': e})
    return {'kind': 'synthetic-composition-experiment', 'results': results,
            'limitation': 'HTTP evaluates supplied snapshots; evidence findings are stipulated, not verified. '
                          'Correction cases model two supplied knowledge states, not a history service.'}
