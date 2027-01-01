"""Local sandbox admission and ledger effect. See docs/verifiable-commitment.md."""
import hashlib
import json
import sqlite3
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from commitment_proofs import canonical, verify, timestamp, ProofRejected

ROOT = Path(__file__).resolve().parents[1]
FORMATS = FormatChecker()
if not {"date-time", "uri", "uri-reference"} <= FORMATS.checkers.keys():
    raise RuntimeError("Install jsonschema[format] for required format validation")


def digest(value):
    return 'sha256:' + hashlib.sha256(canonical(value)).hexdigest()


def schema(record, name):
    documents = [json.loads(p.read_text()) for p in (ROOT / 'schemas').rglob('*.json')]
    resources = [Resource.from_contents(d) for d in documents if '$id' in d]
    registry = Registry().with_resources((r.id(), r) for r in resources)
    doc = json.loads((ROOT / 'schemas' / (name + '.schema.json')).read_text())
    Draft202012Validator(doc, registry=registry, format_checker=FORMATS).validate(record)


def require(condition, reason):
    if not condition:
        raise ProofRejected(reason)


def interval(record, now):
    require(timestamp(record['issued_at']) <= now, 'future issuance')
    require(timestamp(record['effective_from']) <= now < timestamp(record['effective_until']), 'record inactive')


def admit(action, authority, approval, decision, anchors, status_source, database, *, now, fail=False):
    """Admission uses a fresh simulated authoritative status lookup inside transaction.

    Trust, time and source callback are operator inputs. Database is a dedicated
    sandbox ledger; this does not coordinate any external purchasing system.
    """
    require(set(action) == {'transaction', 'task', 'agent', 'principal', 'counterparty', 'action', 'resource', 'amount', 'currency', 'policy'}, 'unsupported action shape')
    require(type(action['amount']) is int and action['amount'] > 0, 'invalid amount')
    canonical(action)
    allowed_authority = set(json.loads((ROOT/'examples/valid/authority-envelope.json').read_text()))
    require(set(authority) == allowed_authority, 'unsupported authority extension or parent chain')
    require(authority['issuer'] == action['principal'], 'principal issuer mismatch')
    schema(authority, 'authority-envelope')
    allowed_decision = set(json.loads((ROOT/'examples/valid/decision-receipt.json').read_text())) | {'authority_digest', 'approval_digest', 'status_digest'}
    require(set(decision) == allowed_decision, 'unsupported decision extension')
    require(set(approval) == {'record_id', 'subject', 'request_digest', 'policy', 'issuer', 'proof'}, 'unsupported approval extension')
    schema(decision, 'decision-receipt')
    interval(authority, now)
    interval(decision, now)
    verify(authority, anchors, purpose='delegation_issuance', subject={'principal': action['principal'], 'agent': action['agent']}, now=now)
    verify(approval, anchors, purpose='governance_decision', subject=action['agent'], now=now)
    verify(decision, anchors, purpose='receipt_signing', subject=action['agent'], now=now)
    require(authority['status'] == 'active' and authority['delegation_mode'] == 'non_delegable', 'inactive or unsupported delegation')
    # This deliberately narrow local policy supports no additional constraints.
    require(authority['action_classes'] == [action['action']] and authority['resource_scope'] == [action['resource']], 'scope mismatch')
    require(authority['purpose_scope'] == ['sandbox-procurement'] and authority['jurisdiction_scope'] == ['IN'], 'unsupported purpose/jurisdiction')
    require(authority['required_approvals'] == [] and authority['prohibitions'] == [], 'unsupported authority conditions')
    require(set(authority['limits']) == {'currency', 'per_transaction'}, 'unsupported limits')
    require(authority['limits']['currency'] == action['currency'] and action['amount'] <= authority['limits']['per_transaction'], 'limit exceeded')
    require(approval['request_digest'] == digest(action) and approval['policy'] == action['policy'], 'approval mismatch')
    require(decision['decision'] == 'allow' and not decision.get('conditions') and 'evidence_scope' not in decision, 'non-admissible decision')
    require(decision['request_digest'] == digest(action) and decision['evaluated_authority_records'] == [authority['record_id']], 'decision binding mismatch')
    require(decision['evaluated_policy_version'] == action['policy'] and decision['evaluator_identity'] == decision['issuer'], 'policy/evaluator mismatch')
    require(timestamp(decision['evaluation_time']) <= now < timestamp(decision['evaluation_time']) + decision['validity_duration_seconds'], 'decision expired')
    require(decision['authority_digest'] == digest(authority) and decision['approval_digest'] == digest(approval), 'context mismatch')
    with sqlite3.connect(database, timeout=10) as db:
        db.execute('CREATE TABLE IF NOT EXISTS effects (transaction_id TEXT PRIMARY KEY, action BLOB NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        # A populated pre-checkpoint ledger cannot establish what status it has
        # already observed. Retain read access, but do not silently migrate it.
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='status_checkpoints'").fetchone():
            require(not db.execute('SELECT 1 FROM effects LIMIT 1').fetchone(), 'legacy ledger lacks status checkpoints')
            db.execute("""CREATE TABLE status_checkpoints (
                issuer TEXT NOT NULL, authority_id TEXT NOT NULL,
                authority_digest TEXT NOT NULL, observed_at INTEGER NOT NULL,
                state TEXT NOT NULL, blocked INTEGER NOT NULL,
                PRIMARY KEY (issuer, authority_id))""")
        status = status_source()
        require(isinstance(status, dict) and set(status) == {'record_id', 'subject', 'observed_at', 'state', 'authority_digest', 'issuer', 'proof'}, 'status unavailable or unsupported')
        verify(status, anchors, purpose='security_suspension', subject=authority['record_id'], now=now)
        require(type(status['observed_at']) is int and 0 <= now-status['observed_at'] <= 120, 'status unavailable/stale/future')
        require(status['authority_digest'] == digest(authority), 'authority changed')
        # The trusted local callback supplies observations, not a globally
        # authoritative revision. Admit no rollback over observed history.
        key = (authority['issuer'], authority['record_id'])
        checkpoint = db.execute('SELECT authority_digest, observed_at, state, blocked FROM status_checkpoints WHERE issuer=? AND authority_id=?', key).fetchone()
        require(status['state'] in ('active', 'revoked'), 'current authority revoked or unknown')
        observed = status['observed_at']
        state = status['state']
        if checkpoint:
            old_digest, old_time, old_state, blocked = checkpoint
            if old_digest != status['authority_digest'] or (observed == old_time and state != old_state):
                db.execute('UPDATE status_checkpoints SET blocked=1 WHERE issuer=? AND authority_id=?', key)
                db.commit()
                raise ProofRejected('conflicting competent status or authority identifier reuse')
            require(not blocked, 'current authority revoked or conflict retained')
            require(observed >= old_time, 'status observation rollback')
        db.execute('INSERT OR REPLACE INTO status_checkpoints VALUES (?, ?, ?, ?, ?, ?)',
                   (*key, status['authority_digest'], observed, state, int(state == 'revoked')))
        # Persist verified observations even when this action is refused or
        # the effect rolls back. Otherwise a denial can erase the very
        # revocation/checkpoint that should prevent a later attempt.
        try:
            require(state == 'active', 'current authority revoked or unknown')
            require(decision['evaluated_status_records'] == [status['record_id']] and decision['status_digest'] == digest(status), 'status context changed')
            existing = db.execute('SELECT action FROM effects WHERE transaction_id=?', (action['transaction'],)).fetchone()
            if existing:
                require(existing[0] == canonical(action), 'idempotency conflict')
                return {'result': 'retry', 'effect_digest': digest(action)}
        except ProofRejected:
            db.commit()
            raise
        db.execute('SAVEPOINT effect')
        try:
            db.execute('INSERT INTO effects VALUES (?, ?)', (action['transaction'], canonical(action)))
            if fail:
                raise RuntimeError('injected executor failure; transaction rolled back')
        except Exception:
            db.execute('ROLLBACK TO effect')
            db.execute('RELEASE effect')
            db.commit()
            raise
        db.execute('RELEASE effect')
    return {'result': 'committed', 'effect_digest': digest(action)}


def observe(database, transaction):
    with sqlite3.connect(database) as db:
        row = db.execute('SELECT action FROM effects WHERE transaction_id=?', (transaction,)).fetchone()
    return None if row is None else json.loads(row[0])


def verify_execution(receipt, action, decision, anchors, database, *, now):
    """Verify signed execution evidence against the actual ledger, not exported claims."""
    schema(decision, 'decision-receipt')
    verify(decision, anchors, purpose='receipt_signing', subject=action['agent'], now=now)
    require(decision['request_digest'] == digest(action) and decision['decision'] == 'allow' and not decision.get('conditions') and 'evidence_scope' not in decision, 'execution decision not admissible')
    interval(receipt, now)
    schema(receipt, 'execution-receipt')
    verify(receipt, anchors, purpose='receipt_signing', subject=action['agent'], now=now)
    require(receipt['issuer'] == receipt['runtime_id'], 'runtime identity mismatch')
    require(receipt['task_id'] == action['task'] and receipt['agent_id'] == action['agent'] and receipt['principal'] == action['principal'], 'execution subject mismatch')
    require(receipt['beneficiary'] == action['counterparty'] and receipt['policy_version'] == action['policy'], 'execution context mismatch')
    require(receipt['authority_decision_receipt'] == decision['record_id'] and receipt['authority_envelope_id'] in decision['evaluated_authority_records'], 'execution decision mismatch')
    require(receipt['action_class'] == action['action'] and receipt['resource'] == action['resource'], 'execution action mismatch')
    require(timestamp(decision['evaluation_time']) <= timestamp(receipt['start_time']) <= timestamp(receipt['completion_time']) <= now, 'execution time mismatch')
    observed = observe(database, action['transaction'])
    require(observed == action, 'no matching observed effect')
    require(receipt['result'] == 'success' and receipt['input_digest'] == digest(action) and receipt['output_digest'] == digest(observed), 'execution digest/result mismatch')
    require(receipt['artifact_digests'] == [digest(observed)] and receipt['side_effects'] == [action['transaction']], 'execution artifacts mismatch')
    return True


def disclose(database, transaction, credential, policy, *, now):
    """Local capability-controlled audit read; operator supplies policy separately.

    Enforces disclosure expiry, not deletion or storage retention. Never expose
    this helper as a remote authentication service.
    """
    import hmac
    token_digest = hashlib.sha256(credential.encode()).hexdigest()
    require(hmac.compare_digest(token_digest, policy['credential_sha256']), 'audit access denied')
    require(policy['valid_from'] <= now < policy['valid_until'], 'audit disclosure window expired')
    require(transaction in policy['transactions'], 'audit scope denied')
    return observe(database, transaction)
