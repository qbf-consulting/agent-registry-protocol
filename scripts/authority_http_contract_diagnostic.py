"""Informative HTTP schema diagnostic for #124; not a conformance waiver."""
import copy
import hashlib
import json
import subprocess
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ("authority-evaluation-result.schema.json", "decision-receipt.schema.json", "common/envelope.schema.json")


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
