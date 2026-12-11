"""Finite synthetic boundary evidence; no service, clock, persistence or dispatch.

The expected records below are constructed from the public deadline rule, not
from either implementation. Invoke with SOURCE_ROOT, SOURCE_COMMIT and OUTPUT.
"""
from copy import deepcopy
from hashlib import sha256
import importlib
import json
from pathlib import Path
import sys


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def typed_equal(left, right):
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        return (left.keys() == right.keys()
                and all(typed_equal(left[k], right[k]) for k in left))
    if type(left) is list:
        return (len(left) == len(right)
                and all(typed_equal(a, b) for a, b in zip(left, right)))
    return left == right


def main():
    source_root = Path(sys.argv[1]).resolve()
    source_commit, output = sys.argv[2], Path(sys.argv[3]).resolve()
    sys.path.insert(0, str(source_root))
    sys.path.insert(0, str(source_root / "tests"))
    reference = importlib.import_module("reference_funding_hold_d1_v3")
    adapter = importlib.import_module("funding_hold_target_adapter_v3")
    policy = {
        "format": 1, "policy_id": "independent-synthetic-deadline-30s",
        "clock_policy": "TRUSTED_UTC_PERSISTENT_HIGH_WATERMARK",
        "max_wait_us": 30000000, "min_query_interval_us": 5000000,
        "max_query_attempts": 4,
        "expiry_action": "DEFAULT_REVIEW_PRESERVE_DEBT_FREEZE_AND_OUTBOX",
    }
    policy_digest = sha256(canonical(policy)).hexdigest()
    action = {"scope": {
        "authority_id": "independent-synthetic-authority",
        "authority_generation": "synthetic-generation-1",
        "account_id": "independent-synthetic-account", "usd_scale": 2,
        "settlement_asset": "USD"}, "allocation_id": "synthetic-root-encumbrance"}
    base_record = {
        "action": action, "policy": policy, "revision": 1,
        "started_us": 0, "deadline_us": 30000000,
        "observed_highwater_us": 29999999, "attempts": 1,
        "last_dispatch_us": 29999999, "default_review": False,
    }
    cases = []

    def envelope(case_id, op, data):
        return {"schema": 3, "case_id": case_id, "op": op, "input": data}

    def expected_response(request, status, value=None):
        return {"schema": 3, "case_id": request["case_id"], "status": status,
                "value": value, "diagnostic_code": None if status == "OK" else
                "REJECTED_INPUT_OR_PRECONDITION", "activation_permission": False,
                "hash_wire": "CODE_CONTRACT_IMPLEMENTED_NOT_RUN"}

    def add_preview(case_id, record, now, dispatch, valid):
        request = envelope(case_id, "wait_preview", {
            "record": record, "now_us": now, "expected_revision": record["revision"],
            "expected_policy_digest": policy_digest, "dispatch_query": dispatch})
        if valid:
            new = deepcopy(record)
            new["observed_highwater_us"] = now
            new["default_review"] = True
            if new != record:
                new["revision"] += 1
            value = {"record": new, "outcome": "DEFAULT_REVIEW",
                     "query_counted": False, "holds_unchanged": True,
                     "activation_permission": False}
            expected = expected_response(request, "OK", value)
        else:
            expected = expected_response(request, "REJECT")
        cases.append((request, expected))

    # The four invalid provided histories are independent of dispatch_query.
    for last in (30000000, 30000001):
        for review in (False, True):
            record = deepcopy(base_record)
            record.update(last_dispatch_us=last, observed_highwater_us=last,
                          default_review=review)
            suffix = str(last) + "-" + str(review).lower()
            add_preview("INDEPENDENT-INVALID-" + suffix, record, last, False, False)
            request = envelope("INDEPENDENT-INVALID-COLLECTION-" + suffix,
                               "wait_records", {"records": [deepcopy(record)]})
            cases.append((request, expected_response(request, "REJECT")))

    # A query at deadline-1 is lawful; later observations must remain accepted.
    for now in (30000000, 30000001):
        for dispatch in (False, True):
            add_preview("INDEPENDENT-VALID-LATE-OBSERVATION-" + str(now) + "-"
                        + str(dispatch).lower(), deepcopy(base_record), now,
                        dispatch, True)
            record = deepcopy(base_record)
            record.update(revision=2, observed_highwater_us=now, default_review=True)
            add_preview("INDEPENDENT-VALID-STICKY-" + str(now) + "-"
                        + str(dispatch).lower(), record, now, dispatch, True)

    emitted = []
    for request, expected in cases:
        before = canonical(request)
        reference_request = reference.load_request(before)
        target_request = adapter.decode_request(before)
        reference_before, target_before = canonical(reference_request), canonical(target_request)
        reference_response = reference.evaluate_request(reference_request)
        target_response = adapter.evaluate(target_request)
        emitted.append({
            "request": request, "request_sha256": sha256(before).hexdigest(),
            "manual_expected": expected, "reference": reference_response,
            "target": target_response,
            "manual_reference_typed_equal": typed_equal(expected, reference_response),
            "manual_target_typed_equal": typed_equal(expected, target_response),
            "reference_target_typed_equal": typed_equal(reference_response, target_response),
            "request_unchanged": before == canonical(request),
            "reference_request_unchanged": reference_before == canonical(reference_request),
            "target_request_unchanged": target_before == canonical(target_request),
        })
    source_files = ("uta/funding_hold_pure.py", "tests/reference_funding_hold_d1_v3.py",
                    "tests/funding_hold_target_adapter_v3.py",
                    "docs/funding-hold-d1-contract-v2.md")
    result = {
        "source_commit": source_commit,
        "source_file_sha256": {name: sha256((source_root / name).read_bytes()).hexdigest()
                               for name in source_files},
        "scope": "finite pure synthetic supplied-history boundaries only",
        "expectation_basis": "public 2bb wait rule; last_dispatch strictly before first deadline",
        "production_approved": False, "actual_dispatch_performed": False,
        "case_count": len(emitted),
        "manual_reference_matches": sum(c["manual_reference_typed_equal"] for c in emitted),
        "manual_target_matches": sum(c["manual_target_typed_equal"] for c in emitted),
        "reference_target_matches": sum(c["reference_target_typed_equal"] for c in emitted),
        "all_requests_unchanged": all(c["request_unchanged"]
                                     and c["reference_request_unchanged"]
                                     and c["target_request_unchanged"] for c in emitted),
        "cases": emitted,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("source_commit", "case_count",
          "manual_reference_matches", "manual_target_matches", "reference_target_matches",
          "all_requests_unchanged")}, sort_keys=True))


if __name__ == "__main__":
    main()
