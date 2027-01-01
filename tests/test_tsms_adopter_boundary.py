"""Adopter-side false-success regressions for TSMM core declaration."""
import importlib.util
import json
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("arpa_tsms", ROOT / "scripts/validate_tsms_external_conformance.py")
tsms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tsms)


def declaration():
    return json.loads((ROOT / "conformance/tsms/external-conformance-declaration.json").read_text())


def test_valid_declaration_and_required_negative_controls():
    d = declaration()
    assert tsms.decision(d["requirements"]) == "PASS"
    for replacement in ("arbitrary", "unsupported", "unknown", None):
        candidate = deepcopy(d["requirements"])
        candidate[0]["support"] = replacement
        assert tsms.decision(candidate) != "PASS"
    candidate = deepcopy(d["requirements"])
    del candidate[0]["support"]
    assert tsms.decision(candidate) != "PASS"


def test_missing_or_invalid_evidence_and_profile_cannot_pass():
    d = declaration()
    for value in ([], None, [""]):
        requirements = deepcopy(d["requirements"])
        requirements[0]["evidence"] = value
        assert tsms.decision(requirements) != "PASS"
    requirements = deepcopy(d["requirements"])
    requirements.append(deepcopy(requirements[0]))
    assert tsms.decision(requirements) == "FAIL"
    assert tsms.decision(d["requirements"], profile_version="999.0.0") == "FAIL"


def test_invalid_evidence_paths_are_rejected():
    d = declaration()
    d["requirements"][0]["evidence"] = ["../../outside-authority"]
    assert tsms.validate_evidence_paths(d)
