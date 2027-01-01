---
layout: default
title: "External receiver appraisal qualification"
nav_exclude: true
document_status: informative
---

# External receiver appraisal qualification (working evidence)

This is repository-controlled evidence for #138, not a Candidate amendment,
conformance certification, production authorization service or independent
interop result. Baseline: ARPA Candidate v0.10.0 and implementation main
`a2d7799afe586d4f9f610e334b1e69154e8ecbc9`. The published IETF -04 track is
unchanged. Successor composition proposals are TIS PR #35, TGA PR #35 and
TSMM PR #82; their acceptance is separate.

## Baseline and ownership

| Proposition | Candidate / contract | Observed path and disposition |
| --- | --- | --- |
| Recognition and competent authority are not inferred from proof or discovery | CAND-001/003/004/008, §§6, 26; recognition and authority-envelope schemas | Reference evaluator explicitly excludes competence/recognition and returns unsigned observations; sandbox verifier uses operator-supplied trust anchors. Independent source evidence remains #113/#114. |
| Delegation does not amplify authority | CAND-002, §18.4, authority-envelope schema | Versioned HTTP rejects unsupported parent chains; sandbox rejects signed unsupported derivation/constraints. This establishes safe refusal in the bounded model, not general multi-hop attenuation. #137 R08 remains. |
| Current, historical and later evidence differ | CAND-005/006/007/012, §§20, 28.4/28.7, historical-resolution schema | Four reference HTTP historical cases; 15 historical vectors (structural) and eight bitemporal selection vectors (executable, #119). Reference HTTP refuses recording cutoff and cannot establish history completeness. #137 R14 and #113 remain. |
| Subject, exact action, policy and decision bind without granting effect | CAND-008/009, §§18.6, 25; reference-authority-input, authority-evaluation-result, decision-receipt, execution-receipt | HTTP canonical request/context digests; unsigned zero-reuse receipt cannot substitute for signed sandbox decision. Actual admission and ledger tests reject mismatches. #137 R16 and #114 remain. |
| Identifier and key replacement preserve authority boundary | CAND-001/003/008, §§12, 20; key-binding, identifier-alias | Basic non-reassignment and alias conflict tests, proof verifier's wrong/revoked key tests; complete controller/key replacement plus re-registration scenario not yet qualified. #137 R18 remains. |
| Evidence claims remain bounded | CAND-010/011/012, conformance-declaration and status schemas | Repository-controlled observations only; no external projection or interoperability assertion added. #137 R17 remains. |

## Executable increment

Run `python -m pytest tests reference/tests -q` and
`python scripts/validate_historical_resolution.py`. The new
`reference/tests/test_receiver_appraisal.py` reuses the canonical network
consumer oracle through the actual Python ASGI route (25 decision cases and
21 negative controls), rejects a malformed authority status URI at the route,
and tests that the unsigned reference receipt cannot enter the signed
sandbox admission path. Its positive control observes a real local SQLite
effect; subsequent refusal on revoked status preserves the original ledger
effect. This is a new connection to the same ledger, not a distributed restart
or cache recovery exercise. The example validator now enforces declared formats
and the versioned Python evaluation/admission paths require active format
handlers. This is a partial #137 R10 correction, not cross-runtime format parity.

### Historical freshness adversarial probe (PR #139 baseline)

With the existing signed sandbox fixture, clone the active status, create a
competently signed revoked status observed at NOW+1, and call `admit` with the
revoked callback: refusal, no effect. Repeat with the older, still-fresh signed
active callback at NOW+1: **committed**, ledger effect observed. Call again with
the revoked callback: refusal, prior ledger effect preserved.

Reproduction at the PR #139 baseline (no network or real authority involved; after the local checkpoint correction below, the older active attempt is refused):

```python
import copy, pathlib, sys, tempfile
sys.path.insert(0, "scripts")
from run_verifiable_commitment import fixture, NOW
from commitment_gate import admit, observe
from commitment_proofs import ProofRejected

a, g, p, active, d, anchors, sign = fixture()
revoked = copy.deepcopy(active)
revoked.update(state="revoked", observed_at=NOW+1)
sign(revoked, "sandbox:status", "security_suspension")
with tempfile.TemporaryDirectory() as tmp:
    db = pathlib.Path(tmp) / "ledger"
    def attempt(status):
        try:
            return admit(a, g, p, d, anchors, lambda: status, db, now=NOW+1)
        except ProofRejected as exc:
            return str(exc)
    print(attempt(revoked), observe(db, a["transaction"]))
    print(attempt(active), observe(db, a["transaction"]) == a)
    print(attempt(revoked), observe(db, a["transaction"]) == a)
```

The callback is explicitly operator-trusted in the sandbox; the 120-second
freshness window and valid signature do not establish a latest competent
observation or persistent anti-rollback. Do not model this probe as a passing
revocation-convergence test. A remote source/checkpoint, conflict policy and
anti-rollback/persistence evidence are required before a current-permission
claim. This residual belongs to #138 WP2, #137 R14/R16 and #113, with operational proof under #114.

### Local checkpoint correction

The bounded sandbox now retains verified status observations in the same SQLite ledger even if an attempted action is refused or the effect rolls back. A recorded revoked status blocks later active replay, including a later signed active assertion and a configured replacement status key. Same-time contradictory competent states and reuse of a grant identifier with changed signed bytes latch a local refusal. A later valid active observation can support an independently rebound decision only when there is no retained revocation/conflict. A populated pre-checkpoint ledger refuses new admissions but preserves reads. The tests in `tests/test_commitment_gate.py` exercise these boundaries; the receiver test also checks an older active retry after prior effect and revocation.

This does not prove rollback prevention by an external source, completeness, latest competent state before the first observation, anti-tamper or distributed restart, nor support lifecycle restoration, controller transfer or legitimate re-registration. The checkpoint compares signed observation times, not a source recording cutoff. No Candidate, wire or release change.

## Portable boundary (partial WP3)

| Field / meaning | Unsigned reference HTTP | Signed sandbox |
| --- | --- | --- |
| Subject, action, policy | Subject and exact request/context digests; fixed policy ID/version | Exact action, policy, approval and authority/status digests; bounded policy |
| Authority source and revision | Supplied record IDs and projection in digest; no authenticated checkpoint | Operator-configured issuer, key, purpose and subject; no independent source checkpoint |
| Time | Request evaluation time, service issuance time, zero reuse | Evaluation and proof intervals, observed status, admission time; no authoritative recording cutoff |
| Conditional / indeterminate | Explicit outcome and unmet approval labels; no fulfilment | Admission requires unconditional signed allow plus exact approval and live callback; rejects unsupported conditions |
| Effect | No effect or reuse claim | Actual SQLite row and signed execution receipt verified against ledger |

These representations serve different purposes and do not support lossless
translation of competence, historical completeness or authorization. Their
canonical byte domains and digests differ. Two local representations are not
two independent implementations. No universal correlation identifier is
necessary. A complete same-action, independently operated external appraisal
and policy comparison remains outstanding under WP2/3.

## Cross-repository disposition

TIS/TGA/TSMM successor validation addresses portable chronology and malformed
classification only. GAAM v0.10.0 time/replay and adopter gateway comparators
are useful structural evidence; #253 retains operational submission and
independent evidence. DTFC DTF-001, 004, 005, 008, 011, 013–019, 021–023, 026,
029–031 already express the relevant failure mechanisms. No distinct new
corpus case is demonstrated by this increment.

AI assistance was used. No release or normative change is authorized by these
local observations.

### Canonical identifier write-path correction

Both reference implementations previously permitted generic record writes to
replace an issued core's canonical identifier; subsequent resolution lost the
original and accepted the substitute. Both write paths now enforce one-time
core registration and prevent non-core overwrite of an issued core ID. The
HTTP loopback harness tests rejected reassignment, duplicate issuance,
record-type substitution, mismatched identity, preservation of resolution and
positive first registration. This is a bounded R18 correction, not proof of
controller transfer, normalization, authenticated registration or distributed
uniqueness. Existing core updates still require a separately authorized
lifecycle mechanism.

### Historical resolution claim containment

An unsigned locally submitted status record previously yielded
`authoritative_complete` and `verified` in TypeScript, even when
`evidence_as_of` was supplied. Python returned provisional indeterminate
history and refused the cutoff. Both HTTP paths now refuse unsupported
recording cutoffs and return indeterminate reconstruction, retention and
historical effect with unavailable integrity for local observations. HTTP
negative controls include missing covering status and both cutoff parameters.
This is R14 claim containment, not authoritative bitemporal reconstruction.
