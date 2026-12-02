"""Informative HTTP schema diagnostic for #124; not a conformance waiver."""
import copy
import hashlib
import json
import subprocess
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker, ValidationError
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ("authority-evaluation-result.schema.json", "decision-receipt.schema.json", "common/envelope.schema.json",
           "authority-envelope.schema.json", "status.schema.json", "reference-authority-input.schema.json")


def validators():
    raw = {name: (ROOT / "schemas" / name).read_bytes() for name in SCHEMAS}
    schemas = {name: json.loads(data) for name, data in raw.items()}
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in schemas.values()
    )
    for schema in schemas.values():
        Draft202012Validator.check_schema(schema)
    return {name: Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())
            for name, schema in schemas.items()}, {name: hashlib.sha256(data).hexdigest() for name, data in raw.items()}


def assessment(validator, instance):
    errors = [{"path": list(e.absolute_path), "schema_path": list(e.absolute_schema_path),
               "keyword": e.validator, "message": e.message}
              for e in validator.iter_errors(instance)]
    return {"status": "invalid" if errors else "valid", "errors": errors}


def observe(request, endpoints, baseline):
    checks, digests = validators()
    # Exact same source vector, one material change per counterexample.
    cases = [("allow", {}, "allow"),
             ("missing-authority", {"authority_envelope": None}, "deny"),
             ("missing-status", {"agent_status": None}, "indeterminate"),
             ("discovery-only", {"profile": "A"}, "not_applicable")]
    results = []
    for name, changes, expected in cases:
        payload = copy.deepcopy(baseline)
        payload.update(changes)
        results.extend(probe(request, endpoints, checks, name, payload, expected))
    conditional = copy.deepcopy(baseline)
    conditional["request"]["amount"] = 200
    conditional["authority_envelope"]["required_approvals"] = [{"condition": "amount > 100", "approval": "supervisor"}]
    results.extend(probe(request, endpoints, checks, "conditional", conditional, "allow_with_conditions"))
    # A malformed nested receipt must not be accepted merely because the outer schema passes.
    example = {"decision": "deny", "reason_codes": ["no_applicable_authority_envelope"],
               "evaluation_time": baseline["request"]["time"],
               "policy": {"id": "synthetic-test", "version": "1", "applicable": True},
               "decision_receipt": {}}
    outer = assessment(checks[SCHEMAS[0]], example)
    nested = assessment(checks[SCHEMAS[1]], example["decision_receipt"])
    if nested["status"] != "invalid":
        raise AssertionError("Malformed nested receipt escaped canonical receipt validation")
    return {"kind": "informative-http-schema-diagnostic", "source_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "schema_sha256": digests, "observations": results,
            "negative_control": {"outer": outer, "receipt": nested},
            "summary": {"observations": len(results),
                        "result_invalid": sum(x["result_schema"]["status"] == "invalid" for x in results),
                        "receipt_invalid": sum(x["receipt_schema"]["status"] == "invalid" for x in results)},
            "assurance_boundary": "Schema assessment only. Invalid is not pass; no proof, authority or execution verification."}


def probe(request, endpoints, checks, name, payload, expected):
    results = []
    for runtime, base in endpoints:
        status, response = request(base, "/authority/evaluate", "POST", payload)
        if status != 200 or response.get("decision") != expected:
            raise AssertionError(f"{runtime}/{name}: unexpected HTTP or decision outcome")
        receipt = response.get("decision_receipt")
        results.append({"runtime": runtime, "case": name, "input": payload, "http_status": status,
                        "expected_decision": expected, "response": response,
                        "result_schema": assessment(checks[SCHEMAS[0]], response),
                        "receipt_schema": assessment(checks[SCHEMAS[1]], receipt) if receipt is not None
                        else {"status": "absent", "errors": []}})
    return results


def verify_canonical(checks, payload, response, expected, authority_ids, conditions):
    checks[SCHEMAS[0]].validate(response)
    assert response["decision"] == expected
    assert response["evaluation_time"] == payload["request"]["time"]
    assert response["policy"] == {
        "id": "arpa:reference:bounded-authority", "version": "1",
        "applicable": expected != "not_applicable",
    }
    assert response.get("conditions", []) == conditions
    if expected == "not_applicable":
        assert "decision_receipt" not in response
        return
    receipt = response["decision_receipt"]
    checks[SCHEMAS[1]].validate(receipt)
    for key in ("decision", "evaluation_time", "reason_codes", "conditions"):
        assert receipt.get(key) == response.get(key), key
    assert receipt["evaluated_authority_records"] == authority_ids
    assert receipt["subject"] == payload["request"]["agent"]
    assert receipt["evaluated_policy_version"] == response["policy"]["version"]
    assert receipt["request_digest"] == expected_digest(payload["request"])
    assert receipt["evaluation_context_digest"] == expected_digest({"input": payload, "policy": response["policy"]})
    assert receipt["evidence_scope"] == "unsigned_reference" and "proof" not in receipt
    assert receipt["validity_duration_seconds"] == 0
    assert receipt["issued_at"] == receipt["effective_from"] != receipt["evaluation_time"]


def wire(value):
    # Fixtures use ASCII object keys. The standard JSON encoder independently
    # computes expected bytes for that subset, including nested arrays.
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def expected_digest(value):
    return "sha256:" + hashlib.sha256(wire(value)).hexdigest()


def canonical_observations(request, endpoints):
    checks, digests = validators()
    agent = "agentreg:example.org:agent-123"
    load = lambda name: json.loads((ROOT / "examples/valid" / f"{name}.json").read_text())
    authority, status = load("authority-envelope"), load("status")
    for record in (authority, status):
        record.pop("proof", None)
    authority.pop("evidence_policy")
    authority["limits"].pop("aggregate")
    status.update(operation="available", restrictions=[])
    baseline = {
        "profile": "C", "agent_status": status, "authority_envelope": authority, "authority_availability": "supplied",
        "request": {"agent": agent, "time": "2026-07-15T10:01:00Z", "action": "purchase.submit",
                    "resource": "account:procurement:regional", "purpose": "approved-supplier-procurement",
                    "currency": "INR", "jurisdiction": "IN", "amount": 20000},
    }
    cases = []

    def case(name, outcome, change, seen=True, conditions=None):
        payload = copy.deepcopy(baseline)
        change(payload)
        ids = [authority["record_id"]] if seen else []
        cases.append((name, payload, outcome, ids, conditions or []))

    case("allow", "allow", lambda x: None)
    case("conditional", "allow_with_conditions", lambda x: x["request"].update(amount=30000),
         conditions=["human-procurement-owner"])
    case("no-authority", "deny", lambda x: x.update(authority_envelope=None, authority_availability="absent"), False)
    case("unavailable-authority", "indeterminate", lambda x: x.update(
        authority_envelope=None, authority_availability="unavailable"), False)
    case("no-status", "indeterminate", lambda x: x.update(agent_status=None), False)
    case("stale", "indeterminate", lambda x: x["agent_status"].update(valid_until=x["request"]["time"]), False)
    case("stale-max-age", "indeterminate", lambda x: x["agent_status"].update(
        observed_at="2026-07-15T09:55:59Z", registration="revoked"), False)
    case("future-observation", "indeterminate", lambda x: x["agent_status"].update(
        observed_at="2026-07-15T10:01:01Z"), False)
    case("discovery", "not_applicable", lambda x: x.update(profile="A"), False)
    # Half-open authority interval at the execution instant; status remains fresh.
    case("at-authority-start", "allow", lambda x: x["authority_envelope"].update(effective_from=x["request"]["time"]))
    case("before-authority-start", "deny", lambda x: x["authority_envelope"].update(effective_from="2026-07-15T10:01:01Z"))
    case("just-before-authority-expiry", "allow", lambda x: x["authority_envelope"].update(effective_until="2026-07-15T10:01:01Z"))
    case("at-authority-expiry", "deny", lambda x: x["authority_envelope"].update(effective_until=x["request"]["time"]))
    # These are supplied status snapshots, not registry historical reconstruction.
    case("revoked-at-execution", "deny", lambda x: x["authority_envelope"].update(status="revoked"))
    case("different-action", "deny", lambda x: x["request"].update(action="purchase.cancel"))
    case("different-resource", "deny", lambda x: x["request"].update(resource="other"))
    case("different-purpose", "deny", lambda x: x["request"].update(purpose="other"))
    case("revoked-status", "deny", lambda x: x["agent_status"].update(registration="revoked"), False)
    case("suspended-grant", "deny", lambda x: x["authority_envelope"].update(status="suspended"))
    case("unsupported-approval", "indeterminate", lambda x: x["authority_envelope"]["required_approvals"][0]
         .update(condition="external approval"))
    case("approval-trailing-newline", "indeterminate", lambda x: x["authority_envelope"]["required_approvals"][0]
         .update(condition="amount > 25000\n"))
    case("new-approval", "allow_with_conditions", lambda x: (
        x["request"].update(amount=30000), x["authority_envelope"]["required_approvals"][0].update(approval="second")),
         conditions=["second"])
    case("array-order", "allow", lambda x: x["authority_envelope"]["action_classes"].reverse())
    case("aggregate-unsupported", "indeterminate", lambda x: x["authority_envelope"]["limits"].update(aggregate=100000))
    case("unicode", "allow", lambda x: x["agent_status"].update(source="registry:\u09ac\U0001F310"))
    primary_reasons = {
        "allow": "within_scope", "conditional": "within_scope",
        "no-authority": "no_applicable_authority_envelope", "no-status": "missing_status_record",
        "unavailable-authority": "authority_evidence_unavailable",
        "stale": "status_stale_past_valid_until",
        "stale-max-age": "status_older_than_policy_max_age",
        "future-observation": "status_not_yet_observed_or_effective",
        "discovery": "profile_a_discovery_only_no_authority_evaluation",
        "unsupported-approval": "unsupported_approval_condition",
    }
    observations, controls = [], []
    for runtime, base in endpoints:
        for name, payload, outcome, ids, conditions in cases:
            http, response = request(base, "/authority/evaluate/v1", "POST", wire(payload))
            assert http == 200, (runtime, name, response)
            verify_canonical(checks, payload, response, outcome, ids, conditions)
            if name in primary_reasons:
                assert response["reason_codes"][0] == primary_reasons[name], (runtime, name, response)
            observations.append({"runtime": runtime, "case": name, "input": payload,
                                 "expected_decision": outcome, "response": response})
            if name == "allow":
                valid = response
        _, conditional = request(base, "/authority/evaluate/v1", "POST", wire(cases[1][1]))
        mutations = [
            ("empty-affirmative-records", valid, "evaluated_authority_records", []),
            ("decision-mismatch", valid, "decision", "deny"),
            ("reason-mismatch", valid, "reason_codes", ["different"]),
            ("time-mismatch", valid, "evaluation_time", "2026-07-15T10:00:00Z"),
            ("digest-mismatch", valid, "evaluation_context_digest", "sha256:" + "0" * 64),
            ("request-digest-mismatch", valid, "request_digest", "sha256:" + "0" * 64),
            ("condition-mismatch", conditional, "conditions", ["other"]),
            ("malformed-nested", valid, "record_type", "decision-receipt"),
            ("proof-on-unsigned-receipt", valid, "proof", {}),
        ]
        for name, response, field, value in mutations:
            tampered = copy.deepcopy(response)
            tampered["decision_receipt"][field] = value
            condition = name == "condition-mismatch"
            try:
                verify_canonical(checks, cases[1][1] if condition else baseline, tampered,
                                 "allow_with_conditions" if condition else "allow",
                                 [authority["record_id"]], ["human-procurement-owner"] if condition else [])
            except (AssertionError, ValidationError):
                controls.append({"runtime": runtime, "case": name, "rejected": True})
            else:
                raise AssertionError(f"{name} escaped canonical validation")
        absent = copy.deepcopy(baseline)
        del absent["authority_envelope"]
        mismatched = copy.deepcopy(baseline)
        mismatched["agent_status"]["agent_id"] = "agentreg:example.org:another"
        unknown = copy.deepcopy(baseline)
        unknown["authority_envelope"]["constraints"] = ["manual"]
        contradictory = {**baseline, "authority_availability": "unavailable"}
        invalid = {
            "contradictory-availability": wire(contradictory),
            "missing-instrumentation": wire(absent), "wrong-subject": wire(mismatched),
            "unknown-material-field": wire(unknown),
            "duplicate": wire(baseline).replace(b'"profile":"C"', b'"profile":"A","profile":"C"'),
            "fraction": wire(baseline).replace(b"20000", b"20000.0"),
            "unsafe-integer": wire(baseline).replace(b"20000", b"9007199254740993"),
            "nonfinite": wire(baseline).replace(b"20000", b"1e309"),
            "noncanonical": b" " + wire(baseline),
            "malformed-unicode": wire(baseline).replace(b'"IN"', b'"\\ud800"'),
            "invalid-time": wire(baseline).replace(b"10:01:00Z", b"25:01:00Z"),
            "year-zero": wire(baseline).replace(b"2026-07-15T10:01:00Z", b"0000-07-15T10:01:00Z"),
        }
        for name, raw in invalid.items():
            http, response = request(base, "/authority/evaluate/v1", "POST", raw)
            assert http == 422 and "decision_receipt" not in response, (runtime, name, response)
            controls.append({"runtime": runtime, "case": name, "rejected": True})
    source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    return {"source_commit": source_commit, "transport": "loopback HTTP /authority/evaluate/v1",
            "schema_sha256": digests, "observations": observations, "negative_controls": controls,
            "summary": {"observations": len(observations), "negative_controls": len(controls)}}
