"""One frozen cache configuration diagnostic; no capacity or production gate.

No UTA import, SQL, profiling or child creation occurs when imported. The host
owns one new child at a time; child entry requires its private stdin gate.
"""
from __future__ import annotations

import argparse
from collections import Counter
import cProfile
import gzip
from datetime import datetime, timezone
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import pstats
import selectors
import sqlite3
import stat
import subprocess
import sys
from time import monotonic, perf_counter_ns
import traceback


BASELINE = "8af7584c0a2fb184246a492b1913c17301966bd8"
PLAN_SHA = "c6b90f2c967aa1ac3c4e5371fa264177a71b11aa5b279d749d8893c25f07e7fb"
REPO = Path(__file__).resolve().parent.parent
PROTECTED = frozenset((4471, 8784, 122905, 122907, 123007, 123009,
                       310035, 310039, 310266, 310269))


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def write_new(path, value):
    data = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
    require(len(data) <= 4 * 1024 * 1024, "report exceeds fixed file bound")
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def load_plan(path, digest):
    data = Path(path).read_bytes()
    require(digest == PLAN_SHA and sha256(data).hexdigest() == PLAN_SHA, "plan hash differs")
    plan = json.loads(data)
    require(plan["financial_source_commit"] == BASELINE, "financial baseline differs")
    return plan


def git(*arguments):
    return subprocess.check_output(["git", *arguments], cwd=REPO, text=True).strip()


def source_pins():
    rows = git("ls-tree", "-rl", BASELINE, "--", "uta").splitlines()
    pins = []
    for row in rows:
        fields, name = row.split("\t", 1)
        mode, kind, blob_id, size = fields.split()
        require(mode == "100644" and kind == "blob", "unsupported runtime source entry")
        data = (REPO / name).read_bytes()
        digest = sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        require(len(data) == int(size) and digest == blob_id, "runtime bytes differ from baseline")
        pins.append({"path": name, "bytes": len(data), "git_blob": blob_id,
                     "sha256": sha256(data).hexdigest()})
    return pins


def data_bound(root, plan):
    files = [path for path in root.rglob("*") if path.is_file()]
    require(len(files) <= plan["bounds"]["files_max"], "logical file count exceeded")
    require(sum(path.stat().st_size for path in files) <= plan["bounds"]["logical_data_bytes_max"],
            "logical byte count exceeded")


def group_function(filename, function):
    if "sqlite3.Connection" in function and "'commit'" in function:
        return "sqlite_commit_api_native_when_distinct"
    if "sqlite3.Connection" in function and "'rollback'" in function:
        return "sqlite_rollback_api_native"
    if "sqlite3.Connection" in function or "sqlite3.Cursor" in function:
        return "sqlite_execute_fetch_other_native"
    if "sqlite3.connect" in function or filename.endswith("sqlite3/dbapi2.py"):
        return "sqlite_connection_setup_native"
    if filename.endswith(("fractions.py", "decimal.py")):
        return "reference_arithmetic"
    if "/json/" in filename or "_json" in function:
        return "json_serialization"
    if filename.endswith(("risk.py", "portfolio.py", "reserve_kernel.py")) or (
            filename.endswith("service.py") and function in ("_risk", "_reserve", "_reserve_reference")):
        return "risk_reserve_python"
    if filename.endswith(("ledger.py", "storage.py")) and function not in (
            "_connect", "_private_file", "_validate_private_info", "_role_transaction", "_role_transaction_body",
            "_using", "transaction", "read_transaction", "inbox_transaction", "_fence_transaction"):
        return "ledger_accounting_python"
    if filename.endswith(("writer_fence.py", "storage.py", "startup.py")):
        return "transaction_guard_python"
    if filename.endswith("decision_audit.py"):
        return "decision_audit_python"
    if filename.endswith("matching.py") and function in ("_remaining", "<lambda>", "<genexpr>"):
        return "book_selection_ordering_python"
    if filename.endswith("matching.py"):
        return "matching_orchestration_python"
    if filename.endswith("profile_cache_config_short.py"):
        return "diagnostic_control_python"
    return "other"


PROFILES = []


class Profile:
    def __init__(self, directory, name):
        self.directory, self.name = directory, name
        self.profiler = cProfile.Profile()
        self.operations = []
        PROFILES.append(self)

    def call(self, label, function, *args, **kwargs):
        started = perf_counter_ns()
        self.profiler.enable()
        try:
            return function(*args, **kwargs)
        finally:
            self.profiler.disable()
            self.operations.append({"label": label, "wall_ns_including_profiler": perf_counter_ns() - started})

    def save(self):
        require(not (self.directory / self.name).exists(), "raw profile already exists")
        self.profiler.dump_stats(self.directory / self.name)
        os.chmod(self.directory / self.name, 0o600)
        stats = pstats.Stats(self.profiler)
        rows, groups = [], Counter()
        commit_calls = 0
        commit_time = None
        for (filename, line, function), (primitive, calls, own, cumulative, _) in stats.stats.items():
            group = group_function(filename, function)
            groups[group] += own
            if group == "sqlite_commit_api_native_when_distinct":
                commit_calls += calls
                commit_time = (commit_time or 0) + own
            rows.append({"file": filename, "line": line, "function": function,
                "primitive_calls": primitive, "calls": calls, "self_seconds": own,
                "cumulative_seconds": cumulative, "exclusive_group": group})
        require(len(rows) <= 4096, "profile row bound exceeded")
        return {"raw_profile": self.name, "operations": self.operations,
            "functions": sorted(rows, key=lambda row: (-row["self_seconds"], row["file"], row["line"])),
            "nonoverlapping_self_seconds_by_group": dict(groups), "total_self_seconds": stats.total_tt,
            "cumulative_times_overlap_do_not_sum": True,
            "native_commit_api_calls": commit_calls, "native_commit_api_self_seconds": commit_time,
            "fsync_seconds": None, "SQL_execute_fetch_duration_is_not_separate_fsync": True,
            "profiling_overhead_included": True}


FIXED_TIME = datetime(2026, 12, 11, tzinfo=timezone.utc)
VARIANTS = ((0, 0), (64, 0), (0, 2), (64, 2))


def synthetic_clock():
    return FIXED_TIME


def native():
    sys.path.insert(0, str(REPO))
    from uta.service import ExchangeService, ServiceError
    from uta.storage import Database
    from uta.matching import Matcher
    from uta.market import MarketSnapshot
    from uta.models import AssetSpec, InstrumentSpec
    from uta.reconciliation import reconcile_exchange
    return locals()


def service(path, api, capacities, mode):
    options = {"clock": synthetic_clock} if mode == "math" else {}
    result = api["ExchangeService"](api["Database"](path), {"USD": 8}, decision_audit=True,
        reserve_cache_size=capacities[0], market_cache_size=capacities[1], **options)
    require(type(result) is api["ExchangeService"], "native class differs")
    require(result.max_price_age.total_seconds() == 5 and result.fee_rate == D(".0004"), "policy differs")
    if mode == "native":
        require(result.clock.__code__.co_filename == str(REPO/"uta/service.py"), "native clock differs")
    with result.database.transaction() as connection:
        settings = {"journal_mode": connection.execute("PRAGMA journal_mode").fetchone()[0],
                    "synchronous": connection.execute("PRAGMA synchronous").fetchone()[0]}
    require(settings == {"journal_mode": "wal", "synchronous": 2}, "WAL/FULL differs")
    return result


def quote(exchange, api, mode):
    with exchange.database.read_transaction() as connection:
        row = connection.execute("SELECT payload FROM uta_market WHERE singleton=1").fetchone()
        version = json.loads(row[0])["version"] + 1 if row else 1
    now = FIXED_TIME if mode == "math" else datetime.now(timezone.utc)
    exchange.publish_market(api["MarketSnapshot"](version, now,
        {"USD": api["AssetSpec"](D(1), D(1))},
        {"BTC-PERP": api["InstrumentSpec"](D(100), D(".1"), D(".05"))}))
    return now


def age(observed, mode):
    now = FIXED_TIME if mode == "math" else datetime.now(timezone.utc)
    delta = now - observed
    microseconds = (delta.days*86400 + delta.seconds)*1000000 + delta.microseconds
    require(-1000000 <= microseconds <= 5000000, "quote stale/future; no retry")
    return microseconds


def cache_stats(exchange):
    return {"reserve": exchange.reserve_cache_stats(), "market": exchange.market_cache_stats()}


def snapshot(exchange):
    with exchange.database.read_transaction() as connection:
        schema = [dict(row) for row in connection.execute("SELECT name,type,tbl_name,sql FROM sqlite_master ORDER BY name")]
        names = [r["name"] for r in schema if r["type"] == "table" and not r["name"].startswith("sqlite_")]
        require(len(names) <= 32 and "uta_spot_orders" not in names, "unexpected table inventory")
        tables = {}
        for name in names:
            require(name.replace("_", "").isalnum(), "unsafe table identifier")
            tables[name] = [dict(row) for row in connection.execute('SELECT * FROM "'+name+'" ORDER BY rowid')]
        sequence = [dict(row) for row in connection.execute("SELECT name,seq FROM sqlite_sequence ORDER BY name")]
        ledger_verified = exchange.ledger.verify(connection=connection)
        require(not list(connection.execute("PRAGMA foreign_key_check")), "foreign key violation")
    return {"schema": schema, "tables": tables, "autoincrement_sequence": sequence, "ledger_verified": ledger_verified}


def write_snapshot(path, value):
    raw = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    require(len(raw) <= 4*1024*1024, "uncompressed snapshot bound exceeded")
    packed = gzip.compress(raw, compresslevel=6, mtime=0)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(packed)
    return {"file": path.name, "uncompressed_bytes": len(raw), "uncompressed_sha256": sha256(raw).hexdigest(),
            "compressed_bytes": len(packed), "compressed_sha256": sha256(packed).hexdigest()}


def table_digests(state):
    return {name: {"rows": len(rows), "canonical_sha256": sha256(canonical(rows).encode()).hexdigest()}
            for name, rows in state["tables"].items()}


def audit_and_projection(state, capacities):
    """Verify every archived identity, then normalize only declared options/refs.

    Every financial field, timestamp, event payload, hash chain and identifier
    is retained. The mathematical fixture has an explicit identical clock.
    """
    data = json.loads(canonical(state))
    tables = data["tables"]
    require(set(tables) == set(EXPECTED_TABLES) or set(tables) == set(EXPECTED_TABLES)-{"uta_matches", "uta_matching_schema"},
            "unplanned table set")
    policies = {}
    for row in tables["uta_risk_policies"]:
        require(row["policy_id"] == "policy:"+sha256(row["payload"].encode()).hexdigest(), "policy hash invalid")
        payload = json.loads(row["payload"])
        require(payload["execution_options"] == {"reserve_cache_size": capacities[0], "market_cache_size": capacities[1]},
                "recorded cache configuration differs")
        payload["execution_options"] = {"reserve_cache_size": "VARIANT", "market_cache_size": "VARIANT"}
        normalized = canonical(payload)
        policies[row["policy_id"]] = "policy:"+sha256(normalized.encode()).hexdigest()
        row["payload"] = normalized
    for row in tables["uta_risk_policies"]:
        row["policy_id"] = policies[row["policy_id"]]
    markets = set()
    for row in tables["uta_market_history"]:
        digest = sha256(row["payload"].encode()).hexdigest()
        require(row["snapshot_id"] == "market:"+digest and row["content_digest"] == digest, "market hash invalid")
        markets.add(row["snapshot_id"])
    artifacts = set()
    for row in tables["uta_code_artifacts"]:
        require(row["artifact_id"] == "artifact:"+sha256(row["manifest"].encode()).hexdigest(), "artifact hash invalid")
        artifacts.add(row["artifact_id"])
    decisions = set()
    for row in tables["uta_risk_decisions"]:
        require(row["decision_id"] == "decision:"+sha256(canonical([row["kind"],row["account_id"],row["business_id"]]).encode()).hexdigest(),
                "decision identity invalid")
        require(row["market_snapshot_id"] in markets and row["artifact_id"] in artifacts and row["policy_id"] in policies,
                "decision archive reference invalid")
        inputs = json.loads(row["input_payload"])
        require((row["pre_version"], row["post_version"]) == (inputs["before"]["version"], inputs["after"]["version"]),
                "decision account versions invalid")
        decisions.add(row["decision_id"])
        row["policy_id"] = policies[row["policy_id"]]
    require(all(row["admission_decision_id"] in decisions for row in tables["uta_orders"]), "order audit link invalid")
    require(all(row["execution_decision_id"] in decisions for row in tables["uta_fills"]), "fill audit link invalid")
    return {"all_user_tables": table_digests(data), "schema_sha256": sha256(canonical(data["schema"]).encode()).hexdigest(),
            "autoincrement_sequence": data["autoincrement_sequence"],
            "ledger_verified": data["ledger_verified"], "verified_audit_counts": {
                "policies": len(policies), "markets": len(markets), "artifacts": len(artifacts), "decisions": len(decisions)}}


EXPECTED_TABLES = (
    "ledger_assets", "ledger_balances", "ledger_events", "ledger_postings", "ledger_schema",
    "uta_accounts", "uta_audit_capability", "uta_authority", "uta_code_artifacts", "uta_config", "uta_deposits",
    "uta_events", "uta_fills", "uta_liabilities", "uta_liquidation_accounts", "uta_market", "uta_market_history",
    "uta_matches", "uta_matching_schema", "uta_orders", "uta_positions", "uta_risk_decisions", "uta_risk_policies", "uta_schema")


def cash(rows, account):
    return F(int(next(r["units"] for r in rows["ledger_balances"] if r["account"] == "customer:"+account and r["asset"] == "USD")), 10**8)


def verify_admission(state):
    rows = state["tables"]
    require(len(rows["uta_orders"]) == 12 and not rows["uta_positions"] and not rows["uta_fills"], "admission counts differ")
    require(len(rows["ledger_events"]) == 16 and len(rows["ledger_postings"]) == 32, "admission journal differs")
    for index in range(16):
        account = "admit-"+str(index)
        require(cash(rows, account) == (1000 if index < 12 else 1), "admission cash differs")
        orders = [r for r in rows["uta_orders"] if r["account_id"] == account]
        require(len(orders) == (1 if index < 12 else 0), "rejected order exists")
        require(next(r["version"] for r in rows["uta_accounts"] if r["account_id"] == account) == (2 if index < 12 else 1),
                "account version differs")
        require(all(r["status"] == "OPEN" and D(r["quantity"]) == 1 and D(r["filled_quantity"]) == 0 and D(r["limit_price"]) == 100
                    and D(r["fee_notional"]) == 0 and D(r["charged_fee"]) == 0 and r["reduce_only"] == 0 for r in orders),
                "admitted order differs")


def verify_matching(exchange, matcher, state, api):
    rows = state["tables"]
    require(len(rows["uta_matches"]) == 8 and len(rows["uta_fills"]) == 16, "match/fill count differs")
    require(len({r["trade_id"] for r in rows["uta_matches"]}) == 8, "duplicate trade")
    require(Counter(r["status"] for r in rows["uta_orders"]) == {"FILLED":16,"OPEN":16}, "order states differ")
    require(len(rows["ledger_events"]) == 18 and len(rows["ledger_postings"]) == 36, "matching journal differs")
    require(len(rows["uta_positions"]) == 2 and sum((F(D(r["fee"])) for r in rows["uta_fills"]),F()) == F(64,100), "position/fees differ")
    require(all(D(r["fee"]) == D(".04") and D(r["realized_pnl"]) == 0 and D(r["price"]) == 100
                and abs(D(r["quantity"])) == 1 for r in rows["uta_fills"]), "fill finance differs")
    for account,sign in (("buyer",1),("seller",-1)):
        require(cash(rows,account) == F(99999968,100), "matching cash differs")
        position = next(r for r in rows["uta_positions"] if r["account_id"] == account)
        require(F(D(position["quantity"])) == sign*8 and F(D(position["cost_basis"])) == sign*800, "position quantity/cost differs")
        orders = [r for r in rows["uta_orders"] if r["account_id"] == account]
        require(len(orders) == 16, "per-account order count differs")
        for index in range(16):
            row = next(r for r in orders if r["order_id"] == "order-"+str(index))
            require(D(row["quantity"]) == sign and D(row["limit_price"]) == 100 and D(row["filled_quantity"]) == (sign if index<8 else 0)
                    and row["status"] == ("FILLED" if index<8 else "OPEN"), "per-order state differs")
    require(all(r["buy_order_id"] == r["sell_order_id"] == "order-"+str(i) for i,r in enumerate(rows["uta_matches"])), "price-time differs")
    with exchange.database.read_transaction() as connection:
        strict = matcher.verify(strict=True, connection=connection)
    require((strict["matches"],strict["paired_fills"],strict["unpaired_fills"]) == (8,16,0), "strict closure differs")
    independent = api["reconcile_exchange"](exchange)
    require(independent["status"] == "passed", "independent cashflow failed")
    return {"strict_matching":strict,"independent_cashflow":independent,"unique_trades":8,"paired_fills":16,"total_fees":"0.64"}


def profile_details(profile, before, after):
    report = profile.save()
    stats = pstats.Stats(profile.profiler)
    counts = {"service_reserve_helper":0,"reference_uncached_formula":0,"reserve_kernel_helper":0,
              "reserve_kernel_uncached_calculate_reserve":0,"market_decode_cache_helper":0,
              "market_from_json_all_callers":0,"market_from_json_direct_cache_caller":0}
    for (file,line,name),(primitive,calls,own,cumulative,callers) in stats.stats.items():
        if file.endswith("/uta/service.py") and name == "_reserve": counts["service_reserve_helper"] += calls
        if file.endswith("/uta/service.py") and name == "_reserve_reference": counts["reference_uncached_formula"] += calls
        if file.endswith("/uta/reserve_kernel.py") and name == "calculate": counts["reserve_kernel_helper"] += calls
        if file.endswith("/uta/reserve_kernel.py") and name == "calculate_reserve": counts["reserve_kernel_uncached_calculate_reserve"] += calls
        if file.endswith("/uta/market_cache.py") and name == "parse": counts["market_decode_cache_helper"] += calls
        if file.endswith("/uta/market.py") and name == "from_json":
            counts["market_from_json_all_callers"] += calls
            for (caller_file,caller_line,caller_name),times in callers.items():
                if caller_file.endswith("/uta/market_cache.py") and caller_name == "parse":
                    counts["market_from_json_direct_cache_caller"] += times[1]
    deltas = {kind:{key:after[kind][key]-before[kind][key] for key in ("hits","misses","evictions")}
              for kind in ("reserve","market")}
    require(counts["reserve_kernel_uncached_calculate_reserve"] == deltas["reserve"]["misses"], "kernel misses/count differ")
    require(counts["reserve_kernel_helper"] == deltas["reserve"]["hits"]+deltas["reserve"]["misses"], "kernel helper/count differ")
    require(counts["market_from_json_direct_cache_caller"] == deltas["market"]["misses"], "decoder misses/count differ")
    require(counts["market_decode_cache_helper"] == deltas["market"]["hits"]+deltas["market"]["misses"], "decoder helper/count differ")
    if before["reserve"]["capacity"] == 0:
        require(counts["reserve_kernel_helper"] == 0 and counts["service_reserve_helper"] == counts["reference_uncached_formula"], "disabled reference count differs")
    else:
        require(counts["reference_uncached_formula"] == 0 and counts["service_reserve_helper"] == counts["reserve_kernel_helper"], "enabled kernel count differs")
    return {**report,"cache_before":before,"cache_after":after,"cache_counter_deltas":deltas,"exact_function_call_counts":counts}


def execute_case(directory, plan, capacities, mode):
    api = native()
    result = {"mode":mode,"capacities":list(capacities),"profiled":mode == "native","stages":{},"success":False}
    started = perf_counter_ns()
    exchange = service(directory/"admission.sqlite3",api,capacities,mode)
    mark = perf_counter_ns();quote(exchange,api,mode)
    result["admission_initial_market_refresh_wall_ns"] = perf_counter_ns()-mark
    exchange.set_kill_switch(False)
    for index in range(16):
        account = "admit-"+str(index)
        exchange.create_account(account)
        exchange.deposit(account,"synthetic-funding","USD",D(1000 if index<12 else 1))
    result["admission_setup_wall_ns"] = perf_counter_ns()-started
    profile = Profile(directory,"admission.prof") if mode == "native" else None
    before = cache_stats(exchange)
    outcomes,quotes = [],[]
    for index in range(16):
        mark = perf_counter_ns();observed = quote(exchange,api,mode);quotes.append(perf_counter_ns()-mark)
        args = ("admit-"+str(index),"order","BTC-PERP",D(1),D(100))
        try:
            receipt = profile.call("admit-"+str(index),exchange.submit_order,*args) if profile else exchange.submit_order(*args)
        except api["ServiceError"] as error:
            require(index>=12 and (error.code,error.status) == ("insufficient_margin",409), "unexpected business failure")
            outcomes.append({"account":index,"outcome":"business_rejection","code":error.code,"status":error.status})
        else:
            require(index<12 and receipt["status"] == "OPEN" and D(receipt["reserved_margin"]) == D("10.04"), "admission receipt differs")
            outcomes.append({"account":index,"outcome":"admission_committed","receipt":receipt})
        age(observed,mode)
        data_bound(directory.parent,plan)
    after = cache_stats(exchange)
    result["stages"]["admission"] = {"committed":12,"business_rejected":4,"outcomes":outcomes,"market_refresh_wall_ns":quotes,
        "cache_before":before,"cache_after":after}
    if profile: result["stages"]["admission"]["profile"] = profile_details(profile,before,after)
    state = snapshot(exchange)
    reopened = service(directory/"admission.sqlite3",api,capacities,mode)
    require(snapshot(reopened) == state, "admission reopen changed any row/schema")
    require(reopened.reserve_cache_stats()["size"] == reopened.market_cache_stats()["size"] == 0, "reopened cache not empty")
    verify_admission(state)
    result["admission_projection"] = audit_and_projection(state,capacities)
    result["admission_raw_table_digests"] = table_digests(state)
    result["admission_snapshot"] = write_snapshot(directory/"admission-state.json.gz",state)
    setup = perf_counter_ns()
    exchange = service(directory/"matching.sqlite3",api,capacities,mode)
    matcher = api["Matcher"](exchange)
    mark = perf_counter_ns();quote(exchange,api,mode)
    setup_quotes = [perf_counter_ns()-mark]
    exchange.set_kill_switch(False)
    for account in ("buyer","seller"):
        exchange.create_account(account);exchange.deposit(account,"synthetic-funding","USD",D(1000000))
    for index in range(16):
        for account,quantity in (("buyer",D(1)),("seller",D(-1))):
            mark = perf_counter_ns();quote(exchange,api,mode);setup_quotes.append(perf_counter_ns()-mark)
            exchange.submit_order(account,"order-"+str(index),"BTC-PERP",quantity,D(100))
    result["matching_setup_wall_ns"] = perf_counter_ns()-setup
    result["matching_setup_market_refresh_wall_ns"] = setup_quotes
    mark = perf_counter_ns();observed = quote(exchange,api,mode);refresh = perf_counter_ns()-mark
    profile = Profile(directory,"service-risk.prof") if mode == "native" else None
    before = cache_stats(exchange);risks=[]
    for index in range(64):
        account = "buyer" if index%2 == 0 else "seller"
        risk = profile.call(str(index),exchange.risk,account) if profile else exchange.risk(account)
        require(tuple(D(risk[k]) for k in ("equity","initial_margin","maintenance_margin","open_order_margin","available_margin"))
            == (D(1000000),D(0),D(0),D("160.64"),D("999839.36")), "native risk differs")
        risks.append(risk);age(observed,mode)
    after = cache_stats(exchange)
    result["stages"]["service_risk"] = {"calls":64,"risks":risks,"setup_admissions":32,"market_refresh_wall_ns":refresh,
        "quote_age_after_us":age(observed,mode),"cache_before":before,"cache_after":after}
    if profile: result["stages"]["service_risk"]["profile"] = profile_details(profile,before,after)
    state = snapshot(exchange)
    exchange = service(directory/"matching.sqlite3",api,capacities,mode)
    matcher = api["Matcher"](exchange,initialize=False)
    require(snapshot(exchange) == state, "pre-matching reopen changed any row/schema")
    require(exchange.reserve_cache_stats()["size"] == exchange.market_cache_stats()["size"] == 0, "matching cache not cold after reopen")
    mark = perf_counter_ns();observed = quote(exchange,api,mode);refresh = perf_counter_ns()-mark
    profile = Profile(directory,"matching.prof") if mode == "native" else None
    before = cache_stats(exchange)
    receipt = profile.call("match_once-8",matcher.match_once,"BTC-PERP",8) if profile else matcher.match_once("BTC-PERP",8)
    require(receipt["confirmed_trades"] == len(receipt["trades"]) == 8 and not receipt["blocked"] and not receipt["cancelled_orders"], "matching receipt differs")
    after = cache_stats(exchange)
    result["stages"]["matching"] = {"receipt_after_commit":receipt,"market_refresh_wall_ns":refresh,
        "quote_age_after_us":age(observed,mode),"cache_before":before,"cache_after":after}
    if profile: result["stages"]["matching"]["profile"] = profile_details(profile,before,after)
    state = snapshot(exchange)
    reopened = service(directory/"matching.sqlite3",api,capacities,mode)
    reopened_matcher = api["Matcher"](reopened,initialize=False)
    require(snapshot(reopened) == state, "matching reopen changed any row/schema")
    require(reopened.reserve_cache_stats()["size"] == reopened.market_cache_stats()["size"] == 0, "final reopen cache not empty")
    result["matching_closure"] = verify_matching(reopened,reopened_matcher,state,api)
    result["matching_projection"] = audit_and_projection(state,capacities)
    result["matching_raw_table_digests"] = table_digests(state)
    result["matching_snapshot"] = write_snapshot(directory/"matching-state.json.gz",state)
    result["same_instance_reopen_all_rows_schema_equal"] = True
    result["work_wall_ns_including_setup_profile_capture_verify"] = perf_counter_ns()-started
    result["success"] = True
    write_new(directory/"report.json",result)
    return result


def child(args):
    require(sys.stdin.buffer.read(1) == b"G", "missing new owned-child gate")
    plan = load_plan(args.plan,args.plan_sha256)
    root = Path(args.out)
    os.sched_setaffinity(0,{0})
    require(sys.version_info[:3] == (3,12,14) and sqlite3.sqlite_version == "3.53.1", "runtime differs")
    mode = "math" if args.child_stage < 4 else "native"
    capacities = VARIANTS[args.child_stage%4]
    directory = root/("case-%02d"%args.child_stage)
    pins = source_pins()
    try:
        result = execute_case(directory,plan,capacities,mode)
        require(pins == source_pins(), "runtime bytes changed")
        origins = {name:str(Path(module.__file__).resolve()) for name,module in sys.modules.items()
                   if (name == "uta" or name.startswith("uta.")) and getattr(module,"__file__",None)}
        require(all(Path(value).is_relative_to(REPO/"uta") for value in origins.values()), "loaded UTA origin differs")
        write_new(directory/"source-and-origins.json",{"pins":pins,"loaded_origins":origins,
            "actual_cpu_affinity":sorted(os.sched_getaffinity(0)),"python":sys.version,"sqlite":sqlite3.sqlite_version})
        data_bound(root,plan)
    except BaseException as error:
        partial = []
        for profile in PROFILES:
            path = profile.directory/profile.name
            if not path.exists():
                profile.profiler.disable()
                profile.profiler.dump_stats(path)
                os.chmod(path,0o600)
            partial.append({"raw_profile":profile.name,"operations":profile.operations})
        write_new(directory/"failure.json",{"error_type":type(error).__name__,"message":str(error),"partial_profiles":partial,
            "status":"FAIL_OR_UNKNOWN_FIRST_RETAINED","no_retry":True})
        raise
    print(json.dumps({"event":"END_CACHE_CASE","case":args.child_stage,"mode":mode,"capacities":capacities,"success":result["success"]}),flush=True)
    return 0


def run_owned(argv, directory, phase, host_deadline, raw_budget):
    captures = {name:open(directory/(name+".txt"),"xb") for name in ("stdout","stderr")}
    started = monotonic()
    process = subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                               cwd=REPO,env={**os.environ,"PYTHONHASHSEED":"0"})
    receipt = {"case":phase,"argv":argv,"new_owned_child_pid":process.pid,"actual_exit_status":None,
               "timed_out":False,"raw_overflow":False}
    selector = selectors.DefaultSelector()
    try:
        require(process.pid not in PROTECTED,"protected child number; gate not released")
        write_new(directory/"invocation.json",receipt)
        for stream,name in ((process.stdout,"stdout"),(process.stderr,"stderr")):
            os.set_blocking(stream.fileno(),False)
            selector.register(stream,selectors.EVENT_READ,name)
        process.stdin.write(b"G");process.stdin.close()
        deadline = min(started+8,host_deadline)
        killed,drain_deadline = False,None
        while selector.get_map() or process.poll() is None:
            now = monotonic()
            if now>=deadline and not killed:
                receipt["timed_out"] = True
                process.kill();killed = True;drain_deadline = now+1
            if drain_deadline is not None and now>=drain_deadline: break
            for key,_ in selector.select(.05):
                data = os.read(key.fileobj.fileno(),65536)
                if not data:
                    selector.unregister(key.fileobj);continue
                remaining = raw_budget[0]
                captures[key.data].write(data[:remaining]);raw_budget[0] -= min(len(data),remaining)
                if len(data)>remaining and not killed:
                    receipt["raw_overflow"] = True
                    process.kill();killed = True;drain_deadline = monotonic()+1
        receipt["actual_exit_status"] = process.wait(timeout=max(.01,min(.5,host_deadline-monotonic())))
        receipt["pipes_complete"] = not selector.get_map()
    finally:
        if process.stdin and not process.stdin.closed: process.stdin.close()
        if process.poll() is None and process.pid not in PROTECTED:
            process.kill()
            try: process.wait(timeout=.5)
            except subprocess.TimeoutExpired: pass
        for stream in (process.stdout,process.stderr):
            if stream: stream.close()
        selector.close()
        for stream in captures.values():
            stream.flush();os.fsync(stream.fileno());stream.close()
        receipt["actual_wall_seconds"] = monotonic()-started
        write_new(directory/"completion.json",receipt)
    return receipt


def host(args):
    started = monotonic()
    plan = load_plan(args.plan,args.plan_sha256)
    require(str(Path(args.out)) == plan["namespace"]["private_new_root"],"namespace differs")
    require(not git("status","--porcelain","--untracked-files=all"),"checkout dirty")
    root = Path(args.out)
    if not root.parent.exists(): root.parent.mkdir(mode=0o700)
    require(stat.S_ISDIR(root.parent.lstat().st_mode) and stat.S_IMODE(root.parent.stat().st_mode) == 0o700
            and root.parent.stat().st_uid == os.geteuid(),"unsafe parent")
    root.mkdir(mode=0o700)
    pins = source_pins()
    context = {"financial_source_commit":BASELINE,"controller_commit":git("rev-parse","HEAD"),
        "controller_sha256":sha256(Path(__file__).read_bytes()).hexdigest(),"plan_sha256":PLAN_SHA,
        "argv":sys.argv,"cwd":str(REPO),"python":sys.version,"sqlite":sqlite3.sqlite_version,"source_pins":pins,
        "relevant_environment":{name:os.environ.get(name) for name in ("PYTHONPATH","PYTHONHASHSEED","PYTHONOPTIMIZE","UTA_BENCH_SOURCE_ROOT","TMPDIR","LANG","TZ")},
        "child_environment_override":{"PYTHONHASHSEED":"0"},"other_teams_active":True,"actual_host_exit_status":None,
        "caller_exit_observation_required":True}
    write_new(root/"context.json",context)
    receipts,success,baseline = [],False,None
    raw_budget = [262144]
    try:
        for case in range(8):
            require(monotonic()<started+110,"host work deadline exhausted")
            directory = root/("case-%02d"%case);directory.mkdir(mode=0o700)
            argv = [sys.executable,str(Path(__file__).resolve()),"--child-stage",str(case),"--plan",str(Path(args.plan).resolve()),
                    "--plan-sha256",PLAN_SHA,"--out",str(root)]
            receipt = run_owned(argv,directory,case,started+110,raw_budget);receipts.append(receipt)
            require(receipt["actual_exit_status"] == 0 and not receipt["timed_out"] and not receipt["raw_overflow"]
                    and receipt["pipes_complete"] and receipt["actual_wall_seconds"]<=10,"first case failed/unknown; stop without retry")
            report_bytes = (directory/"report.json").read_bytes()
            report = json.loads(report_bytes)
            if case == 0:
                baseline = {"report_sha256":sha256(report_bytes).hexdigest(),
                    "admission_projection":report["admission_projection"],"matching_projection":report["matching_projection"],
                    "admission_outcomes":report["stages"]["admission"]["outcomes"],"risk_results":report["stages"]["service_risk"]["risks"],
                    "matching_receipt":report["stages"]["matching"]["receipt_after_commit"]}
                write_new(root/"immutable-math-baseline.json",baseline)
            elif case < 4:
                require(sha256((root/"case-00/report.json").read_bytes()).hexdigest() == baseline["report_sha256"],"baseline changed")
                require(report["admission_projection"] == baseline["admission_projection"] and
                        report["matching_projection"] == baseline["matching_projection"],"mathematical all-table equivalence failed")
                require(report["stages"]["admission"]["outcomes"] == baseline["admission_outcomes"] and
                        report["stages"]["service_risk"]["risks"] == baseline["risk_results"] and
                        report["stages"]["matching"]["receipt_after_commit"] == baseline["matching_receipt"],"mathematical API equivalence failed")
            data_bound(root,plan)
        require(pins == source_pins(),"runtime source changed")
        success = True
    finally:
        files = {str(path.relative_to(root)):{"bytes":path.stat().st_size,"sha256":sha256(path.read_bytes()).hexdigest()}
                 for path in sorted(root.rglob("*")) if path.is_file()}
        summary = {"status":"PASS_CACHE_CONFIG_DIAGNOSTIC_ONLY" if success else "FAIL_OR_UNKNOWN_FIRST_RETAINED",
            "financial_source_commit":BASELINE,"controller_commit":context["controller_commit"],"plan_sha256":PLAN_SHA,
            "actual_child_receipts":receipts,"outer_wall_before_seal_seconds":monotonic()-started,
            "actual_host_exit_status":None,"caller_exit_observation_required":True,"mathematical_all_table_equivalence":success,
            "native_api_financial_closure":success,"files_before_seal":files,"end_to_end_tps":None,"production_approved":False}
        write_new(root/"summary.json",summary)
        data_bound(root,plan)
        require(monotonic()-started<=120,"active120s completion exceeded")
    print(json.dumps({"event":"END_CACHE_DIAGNOSTIC","status":summary["status"],"wall_seconds":monotonic()-started,"outer_exit_status":None}),flush=True)
    return 0 if success else 1


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan",required=True)
    parser.add_argument("--plan-sha256",required=True)
    parser.add_argument("--out",required=True)
    parser.add_argument("--child-stage",type=int,choices=range(8))
    args = parser.parse_args(argv)
    return child(args) if args.child_stage is not None else host(args)


if __name__ == "__main__":
    try: raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)

