"""Informative sandbox proof primitive for #114; no registered ARPA suite.

Only ASCII JSON with safe integer numbers is supported. Proof metadata is signed.
Trust configuration is a verifier-owned input, never taken from the record.
"""
import base64
import json
from datetime import datetime, timezone
from copy import deepcopy
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

SUITE = 'ARPA-Sandbox-Ed25519-v1'
DOMAIN = b'ARPA-SANDBOX-PROOF-v1\x00'


class ProofRejected(ValueError):
    pass


def canonical(value):
    def check(v):
        if v is None or isinstance(v, bool):
            return
        if isinstance(v, int) and abs(v) <= 9007199254740991:
            return
        if isinstance(v, str) and v.isascii():
            return
        if isinstance(v, list):
            for item in v:
                check(item)
            return
        if isinstance(v, dict) and all(isinstance(k, str) and k.isascii() for k in v):
            for item in v.values():
                check(item)
            return
        raise ProofRejected('unsupported canonical input domain')
    check(value)
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def load(data):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ProofRejected('duplicate JSON member')
            result[k] = v
        return result
    value = json.loads(data, object_pairs_hook=pairs)
    canonical(value)
    return value


def signed_bytes(record):
    value = deepcopy(record)
    del value['proof']['value']
    return DOMAIN + canonical(value)


def verify(record, anchors, *, purpose, subject, now):
    """Verify proof and locally configured competence; times are integer seconds.

    This does not resolve institutional authority, status, or execution evidence.
    The caller must supply the expected purpose and subject independently.
    """
    try:
        p = record['proof']
        if set(p) != {'type', 'verification_method', 'purpose', 'created', 'expires', 'value'}:
            raise ProofRejected('unsupported proof metadata or critical extension')
        if p['type'] != SUITE or p['purpose'] != purpose or record['subject'] != subject:
            raise ProofRejected('proof context mismatch')
        anchor = anchors[p['verification_method']]
        if set(anchor) != {'public_key', 'issuer', 'purpose', 'subject', 'valid_from', 'valid_until', 'revoked'}:
            raise ProofRejected('unsupported trust policy')
        created = timestamp(p['created'])
        expires = timestamp(p['expires'])
        for t in (now, anchor['valid_from'], anchor['valid_until']):
            if type(t) is not int:
                raise ProofRejected('invalid time')
        if not created <= now < expires:
            raise ProofRejected('proof outside validity interval')
        if anchor['revoked'] is not False or not anchor['valid_from'] <= created <= now < anchor['valid_until']:
            raise ProofRejected('key inactive')
        if (anchor['issuer'], anchor['purpose'], anchor['subject']) != (record['issuer'], purpose, subject):
            raise ProofRejected('issuer lacks configured competence')
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(anchor['public_key'], validate=True))
        key.verify(base64.b64decode(p['value'], validate=True), signed_bytes(record))
    except ProofRejected:
        raise
    except Exception as exc:
        raise ProofRejected('invalid or unavailable proof/trust material') from exc
    return True


def timestamp(value):
    if not isinstance(value, str) or not value.endswith('Z'):
        raise ProofRejected('expected UTC timestamp')
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if dt.microsecond:
            raise ProofRejected('fractional seconds unsupported')
        return int(dt.timestamp())
    except ValueError as exc:
        raise ProofRejected('invalid UTC timestamp') from exc


def utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace('+00:00', 'Z')
