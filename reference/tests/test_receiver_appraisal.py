"""Repository-controlled receiver tests; not independent interoperability."""
import copy
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from reference.app import app
from scripts.authority_http_contract_diagnostic import canonical_observations, wire

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from commitment_gate import admit, observe
from commitment_proofs import ProofRejected
from run_verifiable_commitment import fixture, NOW


def test_reference_receiver_cannot_reuse_unsigned_allow(tmp_path):
    # Reuse the same canonical consumer diagnostic as the network test, but
    # dispatch through the actual Python ASGI route, not a mocked evaluator.
    with TestClient(app) as client:
        def request(_base, path, method, raw):
            response = client.request(method, path, content=raw,
                                      headers={"Content-Type": "application/json"})
            return response.status_code, response.json()

        report = canonical_observations(request, [("python-asgi", "")])
        baseline = next(row["input"] for row in report["observations"] if row["case"] == "allow")
        malformed = copy.deepcopy(baseline)
        malformed["authority_envelope"]["revocation"]["status_endpoint"] = "not a URI"
        code, body = request("", "/authority/evaluate/v1", "POST", wire(malformed))
        assert code == 422 and "decision_receipt" not in body
    assert report["summary"] == {"observations": 25, "negative_controls": 21}
    affirmative = next(row for row in report["observations"] if row["case"] == "allow")
    receipt = affirmative["response"]["decision_receipt"]
    assert receipt["decision"] == "allow"
    assert receipt["evidence_scope"] == "unsigned_reference"
    assert receipt["validity_duration_seconds"] == 0
    assert "proof" not in receipt

    # The sandbox admission path requires an independently signed, bound
    # decision. The reference receipt is not a substitute for that evidence.
    action, grant, approval, status, decision, anchors, _ = fixture()
    database = tmp_path / "ledger.sqlite"
    with pytest.raises(ProofRejected):
        admit(action, grant, approval, receipt, anchors, lambda: status, database, now=NOW)
    assert not database.exists()
    assert admit(action, grant, approval, decision, anchors, lambda: status,
                 database, now=NOW)["result"] == "committed"
    assert observe(database, action["transaction"]) == action


def test_current_revocation_blocks_retry_without_erasing_effect(tmp_path):
    action, grant, approval, active, decision, anchors, sign = fixture()
    database = tmp_path / "ledger.sqlite"
    assert admit(action, grant, approval, decision, anchors, lambda: active,
                 database, now=NOW)["result"] == "committed"
    revoked = copy.deepcopy(active)
    revoked.update(state="revoked", observed_at=NOW + 1)
    sign(revoked, "sandbox:status", "security_suspension")
    # A new connection performs the status check before reading the existing
    # transaction. Revocation must not authorize another attempt or erase history.
    with pytest.raises(ProofRejected, match="current authority revoked"):
        admit(action, grant, approval, decision, anchors, lambda: revoked,
              database, now=NOW + 1)
    assert observe(database, action["transaction"]) == action
    with pytest.raises(ProofRejected, match="current authority revoked"):
        admit(action, grant, approval, decision, anchors, lambda: active,
              database, now=NOW + 1)
    assert observe(database, action["transaction"]) == action


def test_example_gate_rejects_format_invalid_authority(tmp_path):
    from scripts.validate_examples import build_registry, validate_one
    root = Path(__file__).resolve().parents[2]
    record = json.loads((root / "examples/valid/authority-envelope.json").read_text())
    path = tmp_path / "authority-envelope.json"
    record["revocation"]["status_endpoint"] = "not a URI"
    path.write_text(json.dumps(record))
    assert any("status_endpoint" in error for error in
               validate_one("authority-envelope", path, build_registry()))
