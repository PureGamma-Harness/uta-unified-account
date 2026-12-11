"""Build and validate loaded artifact identities; no DB or activation."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from uta.credit_artifact import (_json, assert_current_credit_artifact,
    credit_artifact_id, credit_code_artifact, parse_credit_artifact)
from uta.decision_audit import code_artifact


def main():
    decision = code_artifact()
    credit = credit_code_artifact()
    raw, identity = _json(credit), credit_artifact_id(credit)
    assert parse_credit_artifact(raw, expected_id=identity) == credit
    assert assert_current_credit_artifact(credit) == credit
    roots = {name: value for name, value in credit["loaded_credit_constants"].items()
             if "_MATCHING_NATIVE_" in name or name.endswith((
                 "._BOOK_SERVICE_BINDINGS", "._BOOK_DATABASE_BINDINGS",
                 "._BOOK_LEDGER_BINDINGS", "._BOOK_AUDIT_BINDINGS", "._BOOK_MATCHER_BINDINGS"))}
    decision_modules = sorted({name.split(".")[1] for name in decision["loaded_engine"]})
    assert len(roots) >= 9  # Defining roots plus matching's imported aliases.
    assert len(decision_modules) == 9
    assert not any(name.startswith("uta.matching.") for name in decision["loaded_engine"])
    print(json.dumps({"decision": {"build_and_json_serialization": True,
        "source_file_count": len(decision["source_files"]),
        "source_digest": decision["source_digest"],
        "manifest_sha256": hashlib.sha256(_json(decision).encode()).hexdigest(),
        "loaded_modules": decision_modules,
        "matching_loaded_authentication": False},
        "credit": {"build_validate_roundtrip_current": True,
            "source_file_count": len(credit["source_files"]),
            "source_digest": credit["source_digest"], "artifact_id": identity,
            "loaded_engine_digest": credit["loaded_engine_digest"],
            "native_guard_root_constant_count": len(roots),
            "native_guard_root_constants": roots,
            "runtime_state_excluded": credit["runtime_state_excluded"],
            "activation_permission": credit["activation_permission"]},
        "scope": "static artifact build only; no DB, authority, archive execution or activation"},
        sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
