"""Versioned, unsigned reference authority evidence over caller-supplied records."""
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from scripts.reference_evaluator import evaluate_authority

SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"
NAMES = ("common/envelope", "status", "authority-envelope", "reference-authority-input",
         "authority-evaluation-result", "decision-receipt")
SCHEMA = {name: json.loads((SCHEMAS / f"{name}.schema.json").read_text()) for name in NAMES}
REGISTRY = Registry().with_resources(
    (schema["$id"], Resource.from_contents(schema)) for schema in SCHEMA.values()
)
FORMATS = FormatChecker()
if not {"date-time", "uri", "uri-reference"} <= FORMATS.checkers.keys():
    raise RuntimeError("Install jsonschema[format] for required format validation")
VALIDATORS = {
    name: Draft202012Validator(schema, registry=REGISTRY, format_checker=FORMATS)
    for name, schema in SCHEMA.items()
}
POLICY_ID = "arpa:reference:bounded-authority"
POLICY_VERSION = "1"


def canonical_json(value):
    """Serialize the bounded UTF-8, safe-integer subset used by this endpoint."""
    if isinstance(value, dict):
        keys = sorted(value, key=lambda key: key.encode("utf-16-be"))
        return "{" + ",".join(canonical_json(key) + ":" + canonical_json(value[key]) for key in keys) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(canonical_json, value)) + "]"
    if type(value) is float or (type(value) is int and abs(value) > 9007199254740991):
        raise ValueError("Outside safe integer JSON subset")
    encoded = json.dumps(value, ensure_ascii=False)
    encoded.encode("utf-8")
    return encoded


def digest(value):
    return "sha256:" + hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def evaluate(raw, issued_at):
    text = raw.decode("utf-8")
    payload = json.loads(text)
    if text != canonical_json(payload) or not VALIDATORS["reference-authority-input"].is_valid(payload):
        raise ValueError("Expected canonical reference authority input")
    request = payload["request"]
    agent = request["agent"]
    status = payload["agent_status"]
    envelope = payload["authority_envelope"]
    if (status is not None and status["agent_id"] != agent) or (
        envelope is not None and (envelope["subject"]["agent"] != agent or
                                  envelope["subject"]["principal"] != envelope["issuer"])
    ):
        raise ValueError("Evidence subject does not match request agent")
    trace = {"authority_records": [], "conditions": []}
    decision, reasons = evaluate_authority(payload, trace=trace)
    time = request["time"]
    policy = {"id": POLICY_ID, "version": POLICY_VERSION, "applicable": decision != "not_applicable"}
    result = {"decision": decision, "reason_codes": reasons, "evaluation_time": time, "policy": policy}
    if trace["conditions"]:
        result["conditions"] = trace["conditions"]
    if policy["applicable"]:
        issuer = "pdp:reference"
        result["decision_receipt"] = {
            "record_id": str(uuid4()), "record_type": "decision_receipt", "schema_version": "1.1.0",
            "issuer": issuer, "subject": agent, "issued_at": issued_at, "effective_from": issued_at,
            "status": "issued", "request_digest": digest(request),
            "evaluation_context_digest": digest({"input": payload, "policy": policy}),
            "decision": decision, "evaluated_authority_records": trace["authority_records"],
            "evaluated_status_records": [], "evidence": [], "governance": [], "supersedes": [],
            "evaluated_policy_version": POLICY_VERSION, "evaluation_time": time,
            "validity_duration_seconds": 0, "evidence_scope": "unsigned_reference", "evaluator_identity": issuer, "reason_codes": reasons,
            **({"conditions": trace["conditions"]} if trace["conditions"] else {}),
        }
    VALIDATORS["authority-evaluation-result"].validate(result)
    return result
