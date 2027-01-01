---
layout: default
title: Reference authority evaluation over HTTP
nav_exclude: true
---

# Reference authority evaluation over HTTP

The Python and TypeScript reference services accept `POST /authority/evaluate/v1`
with a [bounded reference input](../schemas/reference-authority-input.schema.json).
Use Profile C to exercise the evaluation and receipt path. Use Profile A for
discovery-only non-applicability. The request names an agent, action and explicit
evaluation time. Supply the status projection or set it explicitly to JSON null when unavailable.
For authority evidence, use `authority_availability: supplied` with a direct
authority envelope. A null envelope requires `absent` if the supplied context
establishes absence, or `unavailable` if resolution failed or the caller lacks
the evidence. With otherwise usable status, these produce deny and
indeterminate respectively. A missing member, inconsistent availability
claim or mismatched subject returns HTTP 422.

The local policy `arpa:reference:bounded-authority` version `1` evaluates
supplied status freshness at the request time, with a 300-second maximum age
and exclusive validity end. For direct, non-delegable grants it checks action,
resource, purpose, jurisdiction, prohibitions, transaction limits and
`amount > N` approval triggers, where N is a nonnegative integer with at most
15 digits. Matched triggers return the actual approval labels as conditions.
Delegated grants, aggregate limits, external evidence policies, superseding
records and status restrictions are outside this evaluation policy. These
inputs cannot yield an affirmative result where the corresponding checks
are reached. The service does not verify approvals or fulfil conditions.

The Python versioned route requires active URI, URI-reference and date-time format checks. Install the declared requirements (including JSON Schema format extras); malformed format values now fail rather than being silently accepted. This is a partial validation tightening, not a change to the receipt or evidence model.

## Encoding and evidence

Send canonical UTF-8 JSON without a BOM or whitespace outside strings.
Recursively sort object names by UTF-16 code units and preserve array order.
Use standard ECMAScript JSON string escaping, Unicode scalar values and
decimal safe integers only. The services parse and reserialize the body
and require byte equality, which rejects duplicate names, noncanonical encodings,
nonfinite values, unsafe integers and malformed Unicode. This is a bounded
subset of RFC 8785. Request and record times use UTC with whole seconds or
three fractional digits.

The receipt's `request_digest` is the SHA-256 of canonical `input.request`.
Its `evaluation_context_digest` is the SHA-256 of canonical
`{"input": input, "policy": result.policy}`. The context includes supplied
records even if an earlier check stopped evaluation. The evaluated authority
list contains only a record ID reached by the evaluator. The status wire
model is a resolved projection without a canonical record ID, so the receipt
carries an empty status record list and binds the supplied projection through
the context digest. No external policy, source checkpoint or ledger position
is resolved. Evaluation time is the request's evaluation instant. Issuance
time is the service clock.

Profile C receipts carry `evidence_scope: unsigned_reference` and zero
reuse validity. They support reproducibility of the bounded decision and
are returned without persistence. They provide no proof of issuer competence,
live revocation, replay protection, deployment state or action execution.
Even an `allow` is a reference-policy observation over supplied records.
Relying parties must establish current authority through their own trusted
evaluation and enforcement path.

The existing `POST /authority/evaluate` keeps its vector-shaped request and
legacy response, including the `decision-receipt` discriminator and the
full-payload digest subject. Previously collected digests retain their original
semantics, including any omitted nested fields. The standalone TypeScript
receipt helper retains its existing request-only digest for existing callers.
Use the versioned route when comparing canonical request and context digests.

## Reproduce the HTTP checks

From the repository root, run `make setup typescript-check network-interop`.
The network suite exercises both routes against the Python and TypeScript
services. It uses canonical inputs derived from the status and authority
envelope examples, independently recomputes digest values, validates nested
receipts and rejects inconsistent receipts and malformed bodies. The report
is written to `artifacts/typescript/network-interoperability-report.json`.

For a minimal discovery-only request, start the Python service with `make run`
and send the following body from another terminal. Use port 8081 with the
TypeScript reference server started by `npm --prefix typescript run network-server`.

```sh
printf '%s' '{"agent_status":null,"authority_availability":"unavailable","authority_envelope":null,"profile":"A","request":{"action":"purchase.submit","agent":"agentreg:example.org:agent-123","amount":null,"currency":null,"jurisdiction":null,"purpose":null,"resource":null,"time":"2026-07-15T10:01:00Z"}}' |
  curl --fail-with-body -sS -H 'Content-Type: application/json' \
    --data-binary @- http://127.0.0.1:8000/authority/evaluate/v1
```

Expect HTTP 200, `decision: not_applicable`, `policy.applicable: false`
and no receipt. The network report includes complete Profile C request and
response examples for affirmative, conditional and non-affirmative outcomes.
