"""Static local-file/Git-object verification only; no financial tests or network."""
import ast
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[3]
SOURCES = ROOT / "evidence/sources"


def load(path):
    return json.loads(path.read_text())


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main():
    proposed = SOURCES / "official-20261211-v2-proposed"
    reviewed = SOURCES / "official-20261211-review"
    old = SOURCES / "official-20261211"
    frozen = load(reviewed / "first-attempt-freeze.json")
    original_checks = []
    for entry in frozen["original_public_files"]:
        data = (ROOT / entry["relative_path"]).read_bytes()
        match = len(data) == entry["bytes"] and sha256(data).hexdigest() == entry["sha256"]
        assert match
        original_checks.append({"path": entry["relative_path"], "bytes": len(data), "sha256": sha256(data).hexdigest(), "matches_freeze": match})
    manifest_checks = []
    for entry in load(proposed / "proposal-manifest.json")["files"]:
        data = (proposed / entry["path"]).read_bytes()
        match = len(data) == entry["bytes"] and sha256(data).hexdigest() == entry["sha256"]
        assert match
        manifest_checks.append({"path": entry["path"], "bytes": len(data), "sha256": sha256(data).hexdigest(), "matches_manifest": match})
    plan = load(proposed / "request-plan-proposed.json")
    old_plan = load(old / "request-plan.json")
    old_urls = [entry["url"] for entry in old_plan["sources"]]
    new_urls = [entry["url"] for entry in plan["sources"]]
    assert new_urls == old_urls and len(new_urls) == len(set(new_urls)) == 8
    receipt = load(old / "responses.json")
    assert len(receipt["records"]) == 8
    assert all(record["http_status"] == 200 for record in receipt["records"])
    total = sum(record["captured_bytes"] for record in receipt["records"])
    assert total == receipt["total_captured_bytes"] == 3799636
    rows_json = load(reviewed / "traceability-reviewed.json")["rows"]
    rows_csv = list(csv.DictReader(io.StringIO((reviewed / "traceability-reviewed.csv").read_text())))
    assert rows_json == rows_csv
    assert len(rows_json) == 10
    assert all(row["attempt_body_budget_status"] == "UNDETERMINED" and row["budget_acceptance"] == "BLOCKED" for row in rows_json[:8])
    assert [row["evidence_status"] for row in rows_json if row["source_id"] in ("BINANCE-PM-20261211", "BINANCE-PRO-SPAN-20261211")] == ["PARTIAL_CAPTURE_GAP", "GENERIC_PAGE_GAP"]
    test_checks = []
    for entry in load(reviewed / "test-id-static-verification.json")["checks"]:
        path, identifier = entry["test_id"].split("::")
        cls, method = identifier.split(".")
        blob = git("rev-parse", entry["base_commit"] + ":" + path).decode().strip()
        source = git("show", blob)
        tree = ast.parse(source)
        actual = [node.lineno for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and node.name == cls for node in node.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method]
        assert blob == entry["source_blob_id"] and actual == [entry["method_line"]]
        test_checks.append({"test_id": entry["test_id"], "source_blob_id": blob, "method_line": actual[0], "executed": False})
    assert len(test_checks) == 18
    result = {"reviewed_commit": git("rev-parse", "HEAD").decode().strip(), "network_execution": "NOT_RUN", "original_public_files": original_checks, "proposed_manifest_checks": manifest_checks, "same_eight_target_urls": True, "old_receipt_record_count": 8, "old_receipt_terminal_byte_sum": total, "private_objects_independently_read": False, "old_receipt_complete_flags_not_reinterpreted": True, "traceability_csv_json_equal_rows": 10, "old_budget_and_two_content_gaps_retained": True, "test_id_checks": test_checks, "financial_tests_executed": False, "result": "PASS"}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
