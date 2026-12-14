"""Offline Binance PM account and all-symbol CM algo-order reconciliation."""
import json
import re
import sys
from decimal import Decimal

ACCOUNT = "/papi/v1/account"
CM_OPEN = "/papi/v1/cm/algo/openAlgoOrders"


def _check(condition, reason):
    if not condition:
        raise ValueError(reason)


def _number(value, name):
    _check(isinstance(value, str) and len(value) <= 80
           and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value), name)
    return Decimal(value)


def _snapshot(data, now_ms, max_age_ms):
    _check(isinstance(data, dict), "snapshot")
    key = data.get("account_key")
    _check(isinstance(key, str) and key.strip(), "account_key")
    times = []
    for path in (ACCOUNT, CM_OPEN):
        source = data.get(path)
        _check(isinstance(source, dict) and source.get("complete") is True, path)
        stamp = source.get("captured_ms")
        _check(type(stamp) is int and 0 < stamp <= now_ms, "captured_ms")
        _check(now_ms - stamp <= max_age_ms, "stale")
        times.append(stamp)
    account = data[ACCOUNT].get("body")
    _check(isinstance(account, dict), "account")
    fields = ("accountEquity", "actualEquity", "uniMMR")
    metrics = {field: _number(account.get(field), field) for field in fields}
    source = data[CM_OPEN]
    _check(source.get("params") == {}, "filtered CM request")
    rows = source.get("body")
    _check(isinstance(rows, list), "CM orders")
    orders = {}
    for row in rows:
        _check(isinstance(row, dict), "CM row")
        symbol, ident, status = (row.get(k) for k in ("symbol", "algoId", "algoStatus"))
        _check(isinstance(symbol, str) and symbol.strip(), "symbol")
        _check(type(ident) is int and ident > 0, "algoId")
        _check(isinstance(status, str) and status.strip(), "algoStatus")
        _check((symbol, ident) not in orders, "duplicate CM order")
        orders[symbol, ident] = status
    return key, times, metrics, orders


def reconcile(before, after, *, now_ms, max_age_ms):
    """Compare two recent complete captures. Missing IDs require follow-up."""
    _check(type(now_ms) is int and now_ms > 0, "now_ms")
    _check(type(max_age_ms) is int and max_age_ms >= 0, "max_age_ms")
    try:
        key, times, _, old = _snapshot(before, now_ms, max_age_ms)
        current, stamps, metrics, new = _snapshot(after, now_ms, max_age_ms)
        _check(current == key, "different accounts")
        _check(max(times) < min(stamps), "overlapping or reversed captures")
    except ValueError as exc:
        return {"state": "UNKNOWN", "reason": str(exc), "open_count": None}
    missing = sorted(old.keys() - new.keys())
    changed = sorted(k for k in old.keys() & new.keys() if old[k] != new[k])
    return {"state": "REVIEW" if missing or changed else "COMPARED",
            "open_count": len(new), "missing": missing, "status_changed": changed,
            "added": sorted(new.keys() - old.keys()),
            "metrics": {k: format(v, "f") for k, v in metrics.items()}}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _check(key not in result, "duplicate JSON field")
        result[key] = value
    return result


def main():
    try:
        data = json.load(sys.stdin, object_pairs_hook=_unique)
        report = reconcile(**data)
    except (TypeError, ValueError, RecursionError):
        report = {"state": "UNKNOWN", "reason": "invalid input", "open_count": None}
    print(json.dumps(report))
    return {"COMPARED": 0, "REVIEW": 1, "UNKNOWN": 2}[report["state"]]


if __name__ == "__main__":
    sys.exit(main())
