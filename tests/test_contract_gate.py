"""Local CI contract gate: schema, verifier rules and fixture decisions.

tools/ is not a package in this repo (existing tests load tools modules
by path), so verify_contract is loaded with importlib instead of adding
tools/__init__.py.
"""
import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
SCHEMA_PATH = ROOT / "contracts" / "calculative_constitution_contract.schema.json"
TODAY = "2027-01-01"

_spec = importlib.util.spec_from_file_location(
    "verify_contract", ROOT / "tools" / "verify_contract.py")
verify_contract = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify_contract)
evaluate_contract = verify_contract.evaluate_contract


def load_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def load_schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def check_by_id(report, check_id):
    return next(c for c in report["checks"] if c["check_id"] == check_id)


@pytest.mark.parametrize("fixture,decision,exit_code", [
    ("contract_all_pass.json", "ALLOW", 0),
    ("contract_drift_valid.json", "WARN_DRIFT", 0),
    ("contract_drift_expired.json", "BLOCK", 1),
    ("contract_zero_denom_lie.json", "BLOCK", 1),
    ("contract_anti_collusion_not_run_lie.json", "BLOCK", 1),
])
def test_fixture_gate_decisions(fixture, decision, exit_code):
    result = evaluate_contract(load_fixture(fixture), load_schema(), TODAY)
    assert result["gate_decision"] == decision
    assert result["exit_code"] == exit_code
    assert set(result) >= {"gate_decision", "exit_code", "violations",
                           "drift_warnings", "actual_counts"}
    if decision == "BLOCK":
        assert result["violations"]
    else:
        assert result["violations"] == []


def test_fixture_actual_counts_are_recomputed():
    result = evaluate_contract(
        load_fixture("contract_anti_collusion_not_run_lie.json"),
        load_schema(), TODAY)
    # The fixture claims pass=7/not_run=0; the gate recomputes the truth.
    assert result["actual_counts"] == {
        "pass": 6, "fail": 0, "not_run": 1, "xfail_drift": 0}
    codes = " ".join(result["violations"])
    assert "COUNTS_MISMATCH" in codes
    assert "BLIND_EXTERNAL_NOT_RUN" in codes
    assert "ANTI_COLLUSION" in codes


def test_anti_collusion_zero_new_evidence_high_agreement_pass_blocked():
    report = load_fixture("contract_all_pass.json")
    check = check_by_id(report, "CC-DIV-01")
    check["raw_counts"] = {"new_evidence_delta": 0, "agreement_rate": 0.95}
    check["metrics"] = [{"name": "agreement_rate", "numerator": 95,
                         "denominator": 100, "value": 0.95,
                         "undefined_reason": None}]
    result = evaluate_contract(report, load_schema(), TODAY)
    assert result["gate_decision"] == "BLOCK"
    assert result["exit_code"] == 1
    assert any(v.startswith("ANTI_COLLUSION:") for v in result["violations"])


def test_collusion_threshold_is_configurable():
    report = load_fixture("contract_all_pass.json")
    check = check_by_id(report, "CC-DIV-01")
    check["raw_counts"] = {"new_evidence_delta": 0, "agreement_rate": 0.92}
    check["metrics"] = [{"name": "agreement_rate", "numerator": 92,
                         "denominator": 100, "value": 0.92,
                         "undefined_reason": None}]
    schema = load_schema()
    # Default threshold 0.9 (unvalidated placeholder): 0.92 >= 0.9 blocks.
    assert evaluate_contract(report, schema, TODAY)["gate_decision"] == "BLOCK"
    # Raised threshold: the same report passes the guard.
    raised = evaluate_contract(report, schema, TODAY,
                               collusion_agreement_threshold=0.95)
    assert raised["gate_decision"] == "ALLOW"
    assert raised["exit_code"] == 0
    # Boundary is inclusive: agreement == threshold blocks.
    boundary = evaluate_contract(report, schema, TODAY,
                                 collusion_agreement_threshold=0.92)
    assert boundary["gate_decision"] == "BLOCK"
    with pytest.raises(ValueError):
        evaluate_contract(report, schema, TODAY,
                          collusion_agreement_threshold=1.5)


def test_xfail_missing_issue_ref_blocked():
    report = load_fixture("contract_drift_valid.json")
    del check_by_id(report, "CC-DIV-02")["drift_tracking"]["issue_ref"]
    result = evaluate_contract(report, load_schema(), TODAY)
    assert result["gate_decision"] == "BLOCK"
    assert result["exit_code"] == 1
    assert any("DRIFT_TRACKING_MISSING" in v for v in result["violations"])


def test_xfail_missing_drift_tracking_blocked():
    report = load_fixture("contract_drift_valid.json")
    del check_by_id(report, "CC-DIV-02")["drift_tracking"]
    result = evaluate_contract(report, load_schema(), TODAY)
    assert result["gate_decision"] == "BLOCK"
    assert any("DRIFT_TRACKING_MISSING" in v for v in result["violations"])


def test_drift_expires_on_today_is_still_valid():
    report = load_fixture("contract_drift_valid.json")
    check_by_id(report, "CC-DIV-02")["drift_tracking"]["expires_on"] = TODAY
    result = evaluate_contract(report, load_schema(), TODAY)
    assert result["gate_decision"] == "WARN_DRIFT"
    assert result["exit_code"] == 0
    assert result["drift_warnings"]


def test_missing_commit_sha_blocked():
    report = load_fixture("contract_all_pass.json")
    del report["commit_sha"]
    result = evaluate_contract(report, load_schema(), TODAY)
    assert result["gate_decision"] == "BLOCK"
    assert any("MISSING_COMMIT_SHA" in v for v in result["violations"])


def test_zero_denominator_honest_null_is_not_a_lie():
    report = load_fixture("contract_all_pass.json")
    check_by_id(report, "CC-AGG-01")["metrics"] = [{
        "name": "agreement_rate", "numerator": 0, "denominator": 0,
        "value": None, "undefined_reason": "ZERO_DENOMINATOR"}]
    result = evaluate_contract(report, load_schema(), TODAY)
    assert result["gate_decision"] == "ALLOW"


def test_blind_external_with_xfail_blocked():
    report = load_fixture("contract_drift_valid.json")
    report["evidence_tier"] = "BLIND_EXTERNAL"
    report["summary"]["gate_decision"] = "BLOCK"
    result = evaluate_contract(report, load_schema(), TODAY)
    assert result["gate_decision"] == "BLOCK"
    assert any("BLIND_EXTERNAL_XFAIL" in v for v in result["violations"])


def test_blocking_fail_blocked_and_claimed_allow_is_a_lie():
    report = load_fixture("contract_all_pass.json")
    check_by_id(report, "CC-DEP-01")["status"] = "FAIL"
    report["summary"]["counts"] = {"pass": 6, "fail": 1, "not_run": 0,
                                   "xfail_drift": 0}
    result = evaluate_contract(report, load_schema(), TODAY)
    assert result["gate_decision"] == "BLOCK"
    codes = " ".join(result["violations"])
    assert "BLOCKING_FAIL" in codes
    assert "CLAIMED_DECISION_LIE" in codes


def test_schema_declares_draft_2020_12_and_seven_checks():
    schema = load_schema()
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    check_enum = schema["$defs"]["check"]["properties"]["check_id"]["enum"]
    assert check_enum == ["CC-DEP-01", "CC-DEP-02", "CC-DEP-03",
                          "CC-DIV-01", "CC-DIV-02", "CC-AGG-01",
                          "CC-META-01"]


@pytest.mark.parametrize("fixture,decision,exit_code", [
    ("contract_all_pass.json", "ALLOW", 0),
    ("contract_drift_expired.json", "BLOCK", 1),
])
def test_cli_exit_code_and_summary_out(fixture, decision, exit_code, tmp_path):
    summary_out = tmp_path / "gate_summary.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "verify_contract.py"),
         "--report", str(FIXTURES / fixture),
         "--schema", str(SCHEMA_PATH),
         "--today", TODAY,
         "--summary-out", str(summary_out)],
        capture_output=True, text=True)
    assert proc.returncode == exit_code
    printed = json.loads(proc.stdout)
    written = json.loads(summary_out.read_text(encoding="utf-8"))
    assert printed == written
    assert printed["gate_decision"] == decision
    assert printed["exit_code"] == exit_code


def test_cli_collusion_threshold_flag(tmp_path):
    report = load_fixture("contract_all_pass.json")
    check = check_by_id(report, "CC-DIV-01")
    check["raw_counts"] = {"new_evidence_delta": 0, "agreement_rate": 0.92}
    check["metrics"] = [{"name": "agreement_rate", "numerator": 92,
                         "denominator": 100, "value": 0.92,
                         "undefined_reason": None}]
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    base = [sys.executable, str(ROOT / "tools" / "verify_contract.py"),
            "--report", str(report_path), "--schema", str(SCHEMA_PATH),
            "--today", TODAY]
    assert subprocess.run(base, capture_output=True,
                          text=True).returncode == 1
    raised = subprocess.run(
        base + ["--collusion-agreement-threshold", "0.95"],
        capture_output=True, text=True)
    assert raised.returncode == 0
    assert json.loads(raised.stdout)["gate_decision"] == "ALLOW"


def test_evaluate_does_not_mutate_report():
    report = load_fixture("contract_drift_valid.json")
    snapshot = copy.deepcopy(report)
    evaluate_contract(report, load_schema(), TODAY)
    assert report == snapshot
