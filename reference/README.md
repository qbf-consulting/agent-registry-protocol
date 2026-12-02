---
layout: default
title: "ARPA Reference Service"
nav_exclude: true
---

# ARPA Reference Service

This FastAPI service demonstrates ARPA-Core resolution, aliases, events, point-in-time record filtering and the scoped ARPA-Authority evaluator. It is intentionally local-first and not production-ready.

Run with `make run`; API documentation is available at `/docs`. State is in memory unless `ARPA_DB` points to a SQLite file.

## Historical response limitations

The historical endpoint returns `indeterminate` even when it finds a candidate
status: its local SQLite records do not establish complete history, event
coverage or independently verified integrity. Returned requested-time and
current states are provisional observations, not authoritative determinations.
The endpoint cannot reliably reconstruct a retroactive correction or enforce a
recording-time cutoff; requests carrying `evidence_as_of` or
`history_complete_through` are rejected with HTTP 422. A status with an expiry,
a later revocation, a digest, or a local sequence number does not establish
historical completeness or integrity. This narrows prior reference behavior:
clients that relied on `authoritative_complete` or `verified` need to handle
`indeterminate` and `not_available`. The Candidate protocol and optional
bitemporal research profile are unchanged.
