---
layout: default
title: "Verifiable commitment sandbox"
nav_exclude: true
---

# Verifiable commitment sandbox

Informative implementation increment for [#114](https://github.com/qbf-consulting/agent-registry-protocol/issues/114). This exercise establishes local proof verification and a controlled ledger effect. It does not complete #114 or establish institutional authority, independent adoption, production assurance, storage retention enforcement or bilateral commitment.

## Reproduce

From a clean checkout with Python 3.12 and Node 22:

```sh
python3 -m pip install -r scripts/requirements.txt
python3 -m pytest -q tests/test_commitment_proofs.py tests/test_commitment_gate.py
python3 scripts/run_verifiable_commitment.py --output /tmp/arpa-commitment-run
node scripts/verify_commitment_pack.mjs /tmp/arpa-commitment-run /tmp/arpa-commitment-run/trust.json
```

Choose a new output directory for every run. The command refuses an existing directory. Random disposable Ed25519 keys are created in memory. No private keys are exported. Public keys are test material only. Before independent verification an operator must establish and supply their own permitted trust configuration. Copying `trust.json` verifies internal consistency of a generated sandbox, not authenticity of its issuer. The JavaScript consumer shares no Python proof implementation but has the same authoring context; this is cross-language checking, not independent review.

The pack contains canonical action, authority envelope, informative approval and signed status assertion, canonical decision/execution receipts, exported actual effect, public trust material and a manifest. The manifest identifies the source revision and whether the working tree was dirty. SHA-256 values establish copy identity only. The SQLite ledger is retained for inspection. `effect.json` is exported from an observed ledger row, not from an `executed: true` flag. The Node consumer verifies the exported effect binding; it does not itself inspect SQLite. The Python execution verifier additionally reads the actual SQLite ledger and rejects missing or substituted effects, including semantically false receipts signed by a configured signer. The local `disclose` function enforces a separately supplied capability policy, transaction scope and half-open disclosure window; this is an in-process sandbox capability check, not a remote identity service or a deletion guarantee. Authority and decision records are validated against the repository schemas before admission, and the execution receipt against its canonical schema before export.

## Local proof byte contract

`ARPA-Sandbox-Ed25519-v1` is a test-only suite, not a controlled registry addition. Its signature input is the UTF-8 bytes `ARPA-SANDBOX-PROOF-v1` followed by a zero byte and canonical JSON of the complete record with only `proof.value` removed. Proof metadata is therefore authenticated. Canonical JSON here uses sorted ASCII property names, compact separators, ASCII strings, arrays in their original order, booleans, null and integers in the interoperable range ±9007199254740991. Floats, non-ASCII strings and duplicate object members are unsupported. This is a constrained domain, not a full RFC 8785 implementation. Public keys are raw 32-byte Ed25519 keys encoded as base64; signatures are raw 64-byte values encoded as base64. Proof creation and expiry are UTC timestamps. Validity intervals are half-open.

Verifier-owned anchors bind key, issuer, exact subject, purpose, key interval and revocation. Record-supplied keys are never trust anchors. Signature validity is checked separately from local competence, authority scope, exact approval, current status and decision context. The status assertion and approval are informative sandbox artifacts rather than new ARPA record families. Additional decision digest fields are informative fixture extensions. No existing HTTP contract or external profile v1.0 semantics changes.

## Effect and replay boundary

The bounded policy supports a non-delegable grant, one action/resource, INR per-transaction limit, fixed sandbox purpose and jurisdiction, and a mandatory exact-action approval. Unsupported authority fields, parent chains, conditions, prohibitions and limits are rejected. This restriction deliberately avoids claiming a general policy interpreter.

Admission rechecks a simulated authoritative local status source inside a SQLite `BEGIN IMMEDIATE` transaction. This does not solve distributed revocation races or remote status propagation. A receiver-local durable observation checkpoint is keyed by the grant issuer and record ID. It retains the exact authority digest, latest accepted observation time and state. Verified fresh observations persist even when the action is refused or its effect rolls back. An older observation cannot replace a newer one; a same-time contradictory state or reuse of the grant ID with different bytes blocks further admission. A verified revocation is terminal for this deliberately non-restoring sandbox, including across connection reopen and status-key replacement. The checkpoint is not an authoritative source revision, a global latest-state proof, or a controller-transfer protocol. A populated legacy ledger without checkpoint history remains readable but cannot admit actions; use a fresh isolated sandbox ledger rather than infer past status. A unique transaction key and canonical action bytes prevent duplicate writes. Identical retries are allowed only after current evidence revalidation. Changed action/task/policy must pass all bindings and cannot overwrite an existing transaction. Injected executor failure rolls back the write. Receipt signing/export occurs after ledger commit; crash-safe receipt delivery and recovery are not established.

## Evidence and outstanding gates

Tests exercise valid signatures and byte roundtrip; protected metadata; wrong issuer/subject/purpose; revoked or expired keys; proof expiry before/at/after; substituted amount/task/policy; revocation after decision; stale/future status; narrowed grant; unsupported conditions; absent/forged proofs; concurrent duplicate submission; and rollback. Each refusal test checks no new ledger effect where applicable. Additional tests cover refusal persistence, rollback, same-time contradiction, forged status, replacement status key and changed grant bytes under the same identifier.

Repository-controlled evidence now includes clean-checkout reproduction, actual-ledger execution verification, signed false-claim controls, bounded disclosure expiry, and per-test JUnit results uploaded with the pack. The bilateral assessment is in DTFC PR #174; model adequacy and TIS non-mappings are in TSMM PR #77. Those are source-based assessments, not a bilateral runtime.

The original #114 criteria remain open: real institutional authority, independently operated verification, production privacy/retention and interoperability evidence have not been established. Local capability-controlled disclosure does not prove storage deletion. Fixture decisions are constructed and signed for the exercise; the admission gate independently enforces the supported local policy before the effect. This is a sandbox evidence package, not a general evaluator or production procurement implementation. Full programme closure and maintainer acceptance remain separate. No Candidate amendment, IETF revision or release is made.

AI assistance was used for implementation, tests and documentation. Self-review is not independent acceptance.
