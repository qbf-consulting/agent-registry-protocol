---
layout: default
title: "Research Agenda"
nav_exclude: false
nav_order: 4
document_status: informative
permalink: /docs/research-agenda/
---

# Research agenda

This agenda records the research questions that sit around, behind and beyond the Agent Registry Protocol. It is intentionally broader than the current specification while remaining anchored in implementable evidence.

## Research posture

ARPA should not become a catalogue of unconstrained agent-governance aspirations. Every research question should eventually produce at least one of the following:

- a testable requirement;
- a negative result;
- a worked scenario;
- an implementation report;
- a conformance vector;
- an architecture decision record;
- an interoperability profile;
- a governance or assurance note.

## Core research questions

| ID | Question | Near-term artifact |
|---|---|---|
| RQ-001 | What makes an agent registry materially different from a directory, catalogue or discovery endpoint? | Reference architecture and ADR |
| RQ-002 | Which lifecycle states are invariant across domains, and which must remain profile-specific? | Lifecycle conformance vectors |
| RQ-003 | How should delegated authority be verified when agent identity, operator identity, issuer competence and workflow authorization are separated? | Delegation experiment |
| RQ-004 | What evidence must survive deregistration, compromise, retirement, withdrawal or operator transfer? | Evidence-retention experiment |
| RQ-005 | How can registry federation work without laundering trust from a weaker registry into a stronger relying context? | Federation experiment |
| RQ-006 | How should cross-registry discovery distinguish search convenience from authoritative resolution? | Discovery profile |
| RQ-007 | What makes historical reconstruction reliable enough for later dispute, audit or redress? | Historical-resolution evidence profile |
| RQ-008 | How should revocation effectiveness, enforcement convergence and relying-party notification be separated? | Revocation experiment |
| RQ-009 | How can privacy-preserving continuity support accountability without creating universal agent tracking? | Privacy note and vectors |
| RQ-010 | What minimum evidence should an external implementation report contain? | Implementation report guide |
| RQ-011 | How should ARPA compose with trust registries, verifiable credentials, DIDs, A2A, MCP-style agent ecosystems and risk-assessment systems? | Integration maps |
| RQ-012 | What does assurance mean for an agent registry before external certification exists? | Assurance boundary note |

## Active research tranche: retrospective execution-time authority

Under what conditions can an independent verifier establish that an observed agent action was bound to an identifiable organizational decision and performed within the scope of authority effective at execution time, using ARPA-resolved authority state and independently verifiable evidence?

This informative tranche connects RQ-003, RQ-007, RQ-011 and RQ-012. Track progress in [#129](https://github.com/qbf-consulting/agent-registry-protocol/issues/129), with [WP1](https://github.com/qbf-consulting/agent-registry-protocol/issues/130) establishing the temporal baseline, [WP2](https://github.com/qbf-consulting/agent-registry-protocol/issues/131) examining EAGF decision evidence and [WP3](https://github.com/qbf-consulting/agent-registry-protocol/issues/132) examining composite evidence sufficiency. Consolidated findings and architectural disposition remain parent-issue obligations.

The starting baseline is Candidate v0.10.0 at commit `d9b640b39ecf7392f42568a9d39359c894cabddb`, including the bounded HTTP contract in #127. The [historical resolution model](historical-authority-resolution.md) distinguishes requested-time state from current state; the experimental evidence-cutoff profile is not normative. The [reference HTTP evaluation](reference-authority-http.md) produces unsigned reference receipts, not proof of execution. The [receipt binding experiment](operational-receipt-binding.md) checks structural consistency only.

A working hypothesis is that an affirmative determination requires independently established decision provenance and competence, binding to the observed action and executing subject, a defensible execution instant, effective authority and satisfied applicable conditions, and trustworthy evidence lineage. This is a hypothesis to challenge, not an accepted protocol requirement. Missing, conflicting, withheld or unverifiable evidence cannot establish the affirmative proposition. Later material events and the applicable historical-effect rules must be considered without conflating retrospective assessment with current permission.

Independent evidence and receipt verification remain owned by #113 and #114. No EAGF normative dependency, production assurance or interoperability claim is introduced. Research results must distinguish documentary analysis, synthetic fixtures, actual reference consumer execution and independent deployment evidence.

## Interim research findings (WP1 and WP2)

Documentary examination only, against the main baseline above. Candidate sections refer to the repository specification, not the differently numbered published Internet-Draft.

| Proposition | Candidate contract | Evidence boundary |
|---|---|---|
| Effective authority | §§18.4–18.5, HARDENING §2, PP-03 §3: narrowing and half-open intervals | A null end does not defeat revocation; a timestamp asserted by an agent is not proof of execution time. |
| Retrospective state | §§21.4–21.4.2, 28.5: effective history, later events, retention and integrity | Experimental evidence cutoff concerns authoritative recording, not what a client observed. |
| Decision binding | §§18.6, 28.9: request and evaluation context, bounded reuse | An authority evaluation is not necessarily the organization's adoption of a decision. |
| Execution | §25.2 and §§9.5, 14.1: receipt and enforcement boundary | Matching identifiers do not establish actual execution; #114 remains open. |
| Competence | §§9.2–9.3: proof and authority chains are distinct | Independently authenticated evidence must also establish issuer competence. |

The versioned HTTP route evaluates supplied direct grants under a bounded local policy; the legacy route retains different digest semantics. The versioned receipt is unsigned and non-reusable. Neither route alone proves a historical delegation chain, satisfied approval, or external action. Existing historical, authority-at-commitment and operational-receipt-binding checks are wired into `make validate`; the existing checks were executed in CI as described below.

### EAGF revision 04 comparative assessment

Source: [draft-luna-eagf-agent-delegation-semantics-04](https://www.ietf.org/archive/id/draft-luna-eagf-agent-delegation-semantics-04.html), David Luna, 27 November 2026, individual Internet-Draft, intended Informational, work in progress. Full published text examined using the supplied 19-page print copy of the IETF archive TXT (2 December 2026). This assessment covers the draft, not the separate WO-013/014 rule catalogue or the cited EAGF implementation.

| EAGF section | ARPA comparison and residual obligation |
|---|---|
| §5.1 REQ-1 | Candidate §18.4 constrains downstream grants. Organizational purpose and cumulative consumption require applicable policy and evidence; the bounded direct-grant HTTP path does not implement aggregate consumption. |
| §5.2 REQ-2 | §§18.6, 25.2 and 28.9 support evidence linkage, but a decision receipt is not automatically an organizational adoption record. Stable reference, competent adopter and supersession need independent evidence. |
| §5.3 REQ-3 | Action context and inherited constraints overlap with §§18.4 and 22. A handoff may lose organizational context not represented by an ARPA request; no lossless mapping is established. |
| §5.4 REQ-4 | Execution receipts can reference outputs; no business outcome follows merely from tool success. Outcome observation remains external. |
| §5.5 REQ-5 | §§9.2 and 25 distinguish evidentiary obligations from proof alone; independent execution evidence remains #114. |
| §5.6 REQ-6 | ARPA relationship and accountable entity records can contribute evidence; the organizational accountability relationship cannot be inferred from operation alone. |
| §5.7 REQ-7 | §§9.3, 19.12 and 26 preserve contextual reliance boundaries; no automatic trust transfer is established. |
| §5.8 REQ-8 | Historical reconstruction and preserved decision context are complementary, not interchangeable. Later correction of effective state does not rewrite prior knowledge; integrity does not prove completeness or continuing authority. |

### Additional source-grounded findings

- §§3–4 and 5.2: distinguish recommendation, adoption, standing policy, case-specific decision and later release. A no-decision-required rule is a separate branch, outside the affirmative decision-bound proposition. Adverse determinations require a content-bound decision record; for other decisions the record is recommended. A mutable locator is insufficient. A digest without resolvable content and competent adoption is also insufficient. ARPA evaluation receipts cannot substitute for adoption evidence.
- §§5.2–5.3: resolve the actual superseding authorizing act, its validity and revocation, and preserve material context. Distinguish account, approver and observations presented to the approver. Mapping a broader mission to a specific release loses meaning unless those bindings survive.
- §§5.1, 7.2 and 8: organizational purpose and exclusions are not operation entitlements. Aggregate consumption requires a competent accounting source and ordering/concurrency semantics outside the bounded evaluator.
- §§5.5, 7.3: evidence kind and producer labels do not establish independence. A service account may be a competent adopter only under the applicable adoption rule; human-only policies require separate evidence. Non-self-report evidence alone is not necessarily sufficient.
- §§5.8, 6 and 8.1: append-only content binding and third-party verification preserve historical context, not completeness or continuing validity. ARPA can contribute authority status, but not necessarily organizational decision status. A cached validity flag cannot establish a timely authoritative check. EAGF distinguishes design from operational conformance and recommends NOT DEMONSTRATED for missing status evidence.
- §9: scoped disclosure and retention obligations may limit independent reconstruction. Withheld material evidence cannot be converted into success; a verifier may use independently justified privacy-preserving evidence rather than require indiscriminate disclosure.
- §4 prohibits aggregate reliance scores across organizational boundaries; ARPA status dimensions cannot be collapsed into a score that substitutes for competence or authority. Appendix A maps draft requirements to external rule IDs, not their full text. §7 reports author implementation experience, not independently reproduced behavior.

No normative conflict requiring an ARPA amendment has been established. No lossless translation, EAGF conformance or operational interoperability has been demonstrated.

### Existing executable evidence (WP1)

[Validate run 46791185250](https://github.com/qbf-consulting/agent-registry-protocol/actions/runs/46791185250), commit `a22d2d7313e6ec1344e08dbde96e17a5340b1f88`, repository job 143153752396: authority-at-commitment 10/10; historical vectors 15/15; bitemporal selection 8/8; TypeScript historical 15/15 and bitemporal 8/8; Python tests 47 passed; cross-runtime equivalence 33/33; HTTP loopback 13/13. Pages and DCO also passed. The historical Python vector validator checks supplied result records, while bitemporal selection executes a modeled algorithm. The HTTP harness exercises six half-open interval cases through the legacy route and separately calls the canonical diagnostic. The legacy schema diagnostic reports 10 invalid receipts and 10 invalid results; this is not canonical route failure. The cross-runtime composition report explicitly excludes independent observation and actual receipt binding. These are repository-controlled runs, not independent deployment evidence. Targeted canonical scenario coverage still requires inspection and any necessary extension.

### Adversarial implications to carry into WP3

- An authentic decision can be reused for a different action: require binding to subject, exact action, policy and applicable time.
- A grant can be valid at approval yet revoked before execution: evaluate historical authority at an independently evidenced action boundary, not receipt issuance.
- A late correction can change retrospective state without changing the original evidence set: retain both determinations and the recording cutoff.
- Individually valid purchases may exceed an aggregate mandate: require consumption evidence where the policy applies; direct-grant reference allow is insufficient.
- A signed execution receipt may be an authentic self-report rather than externally witnessed occurrence: distinguish proof of origin from evidence of action.

These are analytical counterexamples, not executed tests. No full EAGF conformance, interoperability, or independent assurance is asserted.

## Evaluation criteria

A research output is useful when it improves at least one of these properties:

- **Answerability:** a relying party can answer a concrete authority, lifecycle, delegation or evidence question.
- **Falsifiability:** a claim can be tested, contradicted or narrowed through evidence.
- **Interoperability:** independent systems can exchange state without hidden semantic assumptions.
- **Contestability:** a subject, operator, relying party or affected person can challenge a registry assertion.
- **Operational clarity:** registry operators know what to retain, publish, revoke, suspend, reconstruct or refuse.
- **Assurance value:** the output helps reviewers determine whether a registry claim should be trusted.

## Near-term lab increments

1. **Federated registry experiment** — test conflict, competence and replay behavior across two registries.
2. **Delegated authority experiment** — separate agent identity, operator identity, issuer competence and task authorization.
3. **Historical reconstruction experiment** — reconstruct requested-time state after later withdrawal or compromise.
4. **External implementation report** — define the minimum evidence package for an independently operated implementation.
5. **Assurance composition note** — explain how ARPA evidence can be consumed by adjacent assurance systems without implying certification.

## Non-goals

This agenda does not attempt to standardize all agent behavior, all AI-governance obligations, all runtime safety controls or all legal accountability questions. It focuses on the registry layer and the evidence needed to make registry-mediated reliance inspectable and contestable.

## Research disposition: decision-bound execution (informative)

The proposition is answerable only conditionally: an independent verifier needs an identifiable, content-bound organizational adoption by a competent actor; a binding from that decision to the specific agent, action, context and execution; independently credible evidence of occurrence and execution time; a sufficiently complete and authentic historical authority state effective at that time; and evidence that applicable policy, conditions, limits and non-replay requirements were satisfied. These are research conditions, not a new ARPA conformance profile. Legal effect and current permission remain separate determinations. A signed statement alone establishes neither competence nor occurrence. Failure to establish a required condition yields an indeterminate conclusion; a demonstrated contradiction or violation can support a negative conclusion.

WP1 extends `scripts/authority_http_contract_diagnostic.py`, exercised by `make network-interop`, with canonical HTTP cases at and around the authority interval, revocation, missing or stale status and scope mismatch. The endpoint receives a selected direct grant and status snapshot; it does not select authoritative history, prove the snapshot complete, independently verify signatures, or check revocation elsewhere. A revoked snapshot at execution is not a test of propagation or retrospective discovery. The existing experimental bitemporal selection evaluates a modeled recording cutoff, not the HTTP endpoint's history store.

WP2's comparison above is the source-linked disposition of the pinned EAGF draft. The research identifies complementary concerns, not a demonstrated translation, conformance, interoperability, or normative dependency. Neither ARPA status nor an evaluation receipt establishes adoption of an organizational decision. Privacy-preserving verification remains possible in principle but is not demonstrated here.

WP3 adds `scripts/research_composite_experiment.py` to the existing loopback network harness. Reproduce with `make network-interop`; the generated `artifacts/typescript/network-interoperability-report.json` includes inputs, assumed findings, authority outcomes and composite outcomes for both repository implementations. Positive cases depend on stipulated authentic and competent decision evidence, independent execution, temporal completeness and policy/consumption findings. These booleans are modeled premises, not proof checks. Mutations cover substitution, replay, detected forgery, contradiction, stale or revoked status, scope, unverified execution, missing evidence, unfulfilled conditions and cumulative limits. The cumulative-limit case deliberately shows the bounded endpoint returning allow while the composite result is negative. The correction pair supplies two distinct snapshots representing earlier and later knowledge; it does not execute a historical correction mechanism or establish which snapshot is authoritative. No actual external action, independent witness, evidence authentication, ledger, concurrency control or cross-organizational deployment is exercised.

The experiment demonstrates that supplied authority evaluation is insufficient by itself for decision-bound execution assurance. It does not establish that the required independent evidence is available or that any particular deployment satisfies these conditions. Existing [#113](https://github.com/qbf-consulting/agent-registry-protocol/issues/113) and [#114](https://github.com/qbf-consulting/agent-registry-protocol/issues/114) retain their separate observation, privacy, federation, receipt and verification obligations. Preserve the Candidate's existing normative contracts; no schema, profile, protocol amendment or new issue is justified by this experiment alone.

Release disposition: **commit-only**. This research and its test harness add no consumer-facing protocol capability or compatibility change and do not justify a new versioned baseline by themselves. Reconsider a release when a coherent consumable assurance capability or other independently warranted milestone exists.


### Reference historical-path correction

The Python reference historical endpoint previously reported complete, integrity-verified reconstruction whenever it found a status record. The local store does not establish either claim. The endpoint now reports an indeterminate reconstruction and unavailable integrity verification, and rejects unsupported recording-time cutoff parameters. Returned records and events are provisional: their presence or absence cannot establish complete event coverage, retroactive effect or authority at execution time. Missing status still returns an error. This is a fail-safe correction to the reference implementation, not evidence of complete historical resolution, proof verification, or independently observed execution. See #130 and #129.
