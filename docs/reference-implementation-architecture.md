---
layout: default
title: Reference Implementation Architecture
parent: Documentation
nav_exclude: true
---

# Reference Implementation Architecture

The reference implementation contains a stateful registry, append-only event store, query resolver, materialized current-state projection and authority PDP. SQLite is used only for local reproducibility.

```mermaid
flowchart LR
  C[Client] --> API[REST API]
  API --> R[Authoritative Registry]
  R --> E[Append-only Events]
  E --> I[Projection / Index]
  API --> I
  API --> PDP[Authority Evaluator]
  PDP --> DR[Decision Receipt]
```

The service demonstrates protocol semantics. It does not provide production consensus, key custody, identity proofing, legal authorization or regulatory certification.

## Cross-runtime implementation assurance

The Python reference service remains the stateful reference architecture. The TypeScript track is intentionally separate and should not be described as a replacement reference service at this stage. Its role is to test whether a second runtime can derive equivalent behavior from the same normative ARPA artifacts without sharing evaluator implementation code.

```mermaid
flowchart LR
  N[Normative ARPA artifacts] --> PY[Python reference service]
  N --> TS[TypeScript implementation]
  PY --> CMP[Outcome equivalence checks]
  TS --> CMP
  CMP --> EV[Assurance evidence]
```

## Canonical identifier write boundary

Both reference HTTP services apply the same registration guard to agent core
records submitted via `POST /agents` or `POST /records`. A canonical identifier
and its core record ID cannot be replaced, including by a non-core record.
Rejected writes return 409 without changing resolution of the issued core;
mismatched identifiers return 422. First registration through either route
remains supported. The SQLite guard also checks the exclusion within one SQL
statement; TypeScript retains the guard only for the lifetime of its memory store.

This is an insert-only reference registration boundary, not a complete
authorized core-update or lifecycle-transition implementation. Legitimate
controller changes, migration, identifier normalization, prior corrupt
registrations, authenticated registration and distributed uniqueness remain
outside this correction. It does not change the protocol contract.

Historical HTTP resolution in both runtimes returns provisional, indeterminate
reconstruction and unavailable integrity when only local retained observations
exist. A request for an authoritative recording-time cutoff is refused (422);
a missing covering status is refused (409). The in-memory event sequence is
not a verified lineage mechanism. These response corrections do not implement
authoritative bitemporal history or retrospective effects.
