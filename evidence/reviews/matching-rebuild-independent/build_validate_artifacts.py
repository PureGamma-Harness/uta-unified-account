"""Direct source/loaded artifact checks; no database, startup or authority."""
from hashlib import sha256
import importlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))

from uta.credit_artifact import (assert_current_credit_artifact, credit_artifact_id,
    credit_code_artifact, parse_credit_artifact, _static)
from uta.decision_audit import code_artifact


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False, ensure_ascii=True).encode("utf-8")


ROLES = (
    "uta.matching._has_native_bindings", "uta.matching._snapshot_supported",
    "uta.matching._TransactionBook.__init__", "uta.matching._TransactionBook.best",
    "uta.matching.Matcher.match_once", "uta.credit_artifact._static",
)
ROOTS = {
    "service": ("_MATCHING_NATIVE_EXCHANGE_DEFINITION",),
    "storage": ("_MATCHING_NATIVE_DATABASE_DEFINITION", "_MATCHING_NATIVE_LEDGER_DEFINITION"),
    "decision_audit": ("_MATCHING_NATIVE_AUDIT_DEFINITION",),
    "matching": ("_BOOK_SERVICE_BINDINGS", "_BOOK_DATABASE_BINDINGS", "_BOOK_LEDGER_BINDINGS",
                 "_BOOK_AUDIT_BINDINGS", "_BOOK_MATCHER_BINDINGS", "_BOOK_NATIVE_CONSTRUCTOR",
                 "_BOOK_CLOCK_CODES", "_MATCHING_NATIVE_EXCHANGE_DEFINITION",
                 "_MATCHING_NATIVE_DATABASE_DEFINITION", "_MATCHING_NATIVE_LEDGER_DEFINITION",
                 "_MATCHING_NATIVE_AUDIT_DEFINITION"),
}


def main():
    output, source_commit = Path(sys.argv[1]).resolve(), sys.argv[2]
    output.mkdir(parents=True, exist_ok=True)
    record = {"source_commit": source_commit, "scope": "direct artifact build/validate; no DB or startup",
              "production_approved": False, "builds": {}}
    try:
        decision = code_artifact()
        raw = canonical(decision)
        assert json.loads(raw) == decision
        assert decision["source_digest"] == sha256(canonical(decision["source_files"])).hexdigest()
        (output / "decision-manifest.json").write_bytes(raw + b"\n")
        record["builds"]["decision"] = {"ok": True, "artifact_id": "artifact:" + sha256(raw).hexdigest(),
            "source_digest": decision["source_digest"], "source_count": len(decision["source_files"]),
            "loaded_role_count": len(decision["loaded_engine"]),
            "matching_loaded_roles_present": [name for name in ROLES if name in decision["loaded_engine"]],
            "loaded_scope": "existing nine risk/replay modules; matching covered by source only"}
    except Exception as error:
        record["builds"]["decision"] = {"ok": False, "exception": type(error).__name__,
            "code": getattr(error, "code", None), "message": str(error)}
    try:
        credit = credit_code_artifact()
        raw = canonical(credit)
        identity = credit_artifact_id(credit)
        assert parse_credit_artifact(raw.decode("utf-8"), expected_id=identity) == credit
        assert assert_current_credit_artifact(credit) == credit
        assert all(name in credit["loaded_credit_engine"] for name in ROLES)
        roots = {}
        for module_name, attributes in ROOTS.items():
            module = importlib.import_module("uta." + module_name)
            for attribute in attributes:
                key = module.__name__ + "." + attribute
                serialized = canonical(_static(vars(module)[attribute]))
                fingerprint = sha256(serialized).hexdigest()
                assert credit["loaded_credit_constants"][key] == fingerprint
                roots[key] = {"serialized_bytes": len(serialized), "fingerprint": fingerprint,
                              "constant_map_matches": True}
        (output / "credit-manifest.json").write_bytes(raw + b"\n")
        record["builds"]["credit"] = {"ok": True, "artifact_id": identity,
            "source_digest": credit["source_digest"], "source_count": len(credit["source_files"]),
            "loaded_engine_digest": credit["loaded_engine_digest"], "manifest_bytes": len(raw),
            "matching_helper_roles": {name: credit["loaded_credit_engine"][name] for name in ROLES},
            "definition_and_guard_root_constants": roots, "root_constant_count": len(roots),
            "retained_parse_equal": True,
            "assert_current_equal": True, "activation_permission": credit["activation_permission"],
            "signed": credit["signed"]}
    except Exception as error:
        record["builds"]["credit"] = {"ok": False, "exception": type(error).__name__,
            "code": getattr(error, "code", None), "message": str(error)}
    runtime = sorted(Path("uta").rglob("*.py")) + [Path("uta/dashboard.html")]
    inventory = {str(path): sha256(path.read_bytes()).hexdigest() for path in sorted(runtime)}
    record["runtime_inventory"] = inventory
    record["runtime_inventory_count"] = len(inventory)
    record["runtime_inventory_sha256"] = sha256(canonical(inventory)).hexdigest()
    record["passed"] = all(value["ok"] for value in record["builds"].values())
    (output / "first-result.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"source_commit": source_commit, "passed": record["passed"],
        "runtime_inventory_count": len(inventory), "runtime_inventory_sha256": record["runtime_inventory_sha256"],
        "builds": {name: {key: value for key, value in summary.items()
                           if key not in ("definition_and_guard_root_constants", "matching_helper_roles")}
                   for name, summary in record["builds"].items()}}, sort_keys=True))
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
