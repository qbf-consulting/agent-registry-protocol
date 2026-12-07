"""Challenge the externally consumable bytes and verifier-owned trust boundary."""
import base64
import copy
import sys
from pathlib import Path
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from commitment_proofs import SUITE, ProofRejected, canonical, load, signed_bytes, verify, utc


@pytest.fixture
def signed():
    key = Ed25519PrivateKey.generate()
    record = {'issuer': 'sandbox:principal', 'subject': 'sandbox:agent', 'amount': 90000,
              'proof': {'type': SUITE, 'verification_method': 'local:key:1',
                        'purpose': 'delegation_issuance', 'created': utc(100), 'expires': utc(200)}}
    record['proof']['value'] = ''
    record['proof']['value'] = base64.b64encode(key.sign(signed_bytes(record))).decode()
    anchors = {'local:key:1': {'public_key': base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode(),
                             'issuer': 'sandbox:principal', 'subject': 'sandbox:agent',
                             'purpose': 'delegation_issuance', 'valid_from': 50, 'valid_until': 250, 'revoked': False}}
    return record, anchors


def check(record, anchors, now=150):
    return verify(record, anchors, purpose='delegation_issuance', subject='sandbox:agent', now=now)


def test_positive_and_roundtrip(signed):
    r, a = signed
    assert check(load(canonical(r)), a)
    assert canonical({'b': 2, 'a': [1, 2]}) == b'{"a":[1,2],"b":2}'


@pytest.mark.parametrize('now,accepted', [(99, False), (100, True), (199, True), (200, False), (201, False)])
def test_half_open_proof_validity(signed, now, accepted):
    r, a = signed
    if accepted:
        assert check(r, a, now)
    else:
        with pytest.raises(ProofRejected): check(r, a, now)


@pytest.mark.parametrize('field,value', [('amount',90001), ('issuer','other'), ('subject','other')])
def test_substitution(signed, field, value):
    r, a = signed
    r[field] = value
    with pytest.raises(ProofRejected): check(r, a)


@pytest.mark.parametrize('field,value', [('purpose','receipt_signing'), ('created',99), ('expires',201), ('verification_method','attacker'), ('critical',['unknown']), ('value','AAAA')])
def test_protected_metadata(signed, field, value):
    r, a = signed
    r['proof'][field] = value
    with pytest.raises(ProofRejected): check(r, a)


@pytest.mark.parametrize('field,value', [('issuer','other'), ('subject','other'), ('purpose','receipt_signing'), ('revoked',True), ('valid_until',150), ('valid_from',101)])
def test_valid_signature_incompetent_or_inactive_key(signed, field, value):
    r, a = signed
    a['local:key:1'][field] = value
    with pytest.raises(ProofRejected): check(r, a)


def test_self_supplied_key_not_trusted(signed):
    r, a = signed
    r['public_key'] = a['local:key:1']['public_key']
    with pytest.raises(ProofRejected): check(r, {})


@pytest.mark.parametrize('data', ['{"a":1,"a":2}', '{"a":1.0}', '{"a":NaN}', '{"a":9007199254740992}', '{"a":"é"}'])
def test_ambiguous_or_unsupported_bytes(data):
    with pytest.raises(ProofRejected): load(data)
