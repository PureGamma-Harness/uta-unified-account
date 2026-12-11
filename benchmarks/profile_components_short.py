"""One frozen synthetic component diagnostic; no capacity or production gate.

No UTA import, SQL, profiling or child creation occurs when imported. The host
owns one new child at a time; child entry requires its private stdin gate.
"""
from __future__ import annotations

import argparse
from collections import Counter
import cProfile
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
PLAN_SHA = "0c74b237d89c6d22d67e4855a9e97a643568a00daaf611fa472d55602b6dcdbe"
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
    if filename.endswith("profile_components_short.py"):
        return "diagnostic_control_python"
    return "other"


class Profile:
    def __init__(self, directory, name):
        self.directory, self.name = directory, name
        self.profiler = cProfile.Profile()
        self.operations = []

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


def native():
    sys.path.insert(0, str(REPO))
    from uta.service import ExchangeService, ServiceError
    from uta.storage import Database
    from uta.matching import Matcher
    from uta.market import MarketSnapshot
    from uta.models import Account, AssetSpec, InstrumentSpec, Position
    from uta.risk import calculate_risk
    return locals()


def quote(exchange, api):
    with exchange.database.read_transaction() as connection:
        row = connection.execute("SELECT payload FROM uta_market WHERE singleton=1").fetchone()
        version = json.loads(row[0])["version"] + 1 if row else 1
    observed = datetime.now(timezone.utc)
    snapshot = api["MarketSnapshot"](version, observed, {"USD": api["AssetSpec"](D(1), D(1))},
        {"BTC-PERP": api["InstrumentSpec"](D(100), D(".1"), D(".05"))})
    exchange.publish_market(snapshot)
    return observed


def exchange_at(path, api):
    return api["ExchangeService"](api["Database"](path), {"USD": 8}, decision_audit=True)


def settings(exchange):
    with exchange.database.transaction() as connection:
        observed = {"journal_mode": connection.execute("PRAGMA journal_mode").fetchone()[0],
                    "synchronous": connection.execute("PRAGMA synchronous").fetchone()[0]}
    require(observed == {"journal_mode": "wal", "synchronous": 2}, "WAL/FULL differs")
    require(exchange.max_price_age.total_seconds() == 5 and exchange.fee_rate == D(".0004"), "native risk policy differs")
    return observed


def capture(exchange, matching):
    tables = ["ledger_events", "ledger_postings", "ledger_balances", "uta_schema", "uta_config",
              "uta_accounts", "uta_orders", "uta_positions", "uta_fills", "uta_events", "uta_market"]
    if matching:
        tables += ["uta_matching_schema", "uta_matches"]
    with exchange.database.read_transaction() as connection:
        schema = [dict(row) for row in connection.execute("SELECT name,type,tbl_name,sql FROM sqlite_master ORDER BY name")]
        names = [row["name"] for row in schema if row["type"] == "table" and not row["name"].startswith("sqlite_")]
        require(len(names) <= 64 and "uta_spot_orders" not in names, "unsupported table inventory")
        all_table_digests = {}
        for name in names:
            require(name.replace("_", "").isalnum(), "unexpected table identifier")
            digest = sha256()
            count = 0
            for row in connection.execute('SELECT * FROM "' + name + '" ORDER BY rowid'):
                digest.update((canonical(dict(row)) + "\n").encode())
                count += 1
            all_table_digests[name] = {"rows": count, "canonical_rows_sha256": digest.hexdigest()}
        rows = {name: [dict(row) for row in connection.execute('SELECT * FROM "' + name + '" ORDER BY rowid')]
                for name in tables}
        ledger_verified = exchange.ledger.verify(connection=connection)
    return {"schema": schema, "tables": rows, "all_user_table_digests": all_table_digests,
            "ledger_verified": ledger_verified}


def balance(snapshot, account):
    rows = snapshot["tables"]["ledger_balances"]
    row = next(row for row in rows if row["account"] == "customer:" + account and row["asset"] == "USD")
    return F(int(row["units"]), 100000000)


def quote_age(observed):
    delta = datetime.now(timezone.utc) - observed
    value = (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds
    require(-1000000 <= value <= 5000000, "native quote age invalid; no refresh/retry")
    return value


def phase_work(stage, root, directory, plan):
    api = native()
    profile = None
    result = {"stage": stage, "profile": None, "wall_setup_ns": 0}
    started = perf_counter_ns()
    try:
        if stage == 1:
            account = api["Account"]({"USD": D(1000)}, {"BTC-PERP": api["Position"]("BTC-PERP", D(1), D(100))})
            assets = {"USD": api["AssetSpec"](D(1), D(1))}
            instruments = {"BTC-PERP": api["InstrumentSpec"](D(100), D(".1"), D(".05"))}
            profile = Profile(directory, "memory-risk.prof")
            for index in range(2000):
                risk = profile.call(str(index), api["calculate_risk"], account, assets, instruments)
                require((risk.equity, risk.initial_margin, risk.maintenance_margin, risk.open_order_margin,
                    risk.available_margin, risk.margin_ratio) == (D(1000), D(10), D(5), D(0), D(990), D(200)), "reference risk differs")
            result.update(completed_reference_calculations=2000, business_acceptances=None, business_rejections=None)
        elif stage == 2:
            exchange = exchange_at(root/"admission.sqlite3", api)
            result["sqlite"] = settings(exchange)
            quote(exchange, api)
            exchange.set_kill_switch(False)
            for index in range(16):
                account = "admit-" + str(index)
                exchange.create_account(account)
                exchange.deposit(account, "synthetic-funding", "USD", D(1000 if index < 12 else 1))
            result["wall_setup_ns"] = perf_counter_ns() - started
            profile = Profile(directory, "admission.prof")
            outcomes = []
            quote_wall = 0
            for index in range(16):
                before = perf_counter_ns()
                observed = quote(exchange, api)
                quote_wall += perf_counter_ns() - before
                try:
                    receipt = profile.call("admit-" + str(index), exchange.submit_order,
                        "admit-" + str(index), "order", "BTC-PERP", D(1), D(100))
                except api["ServiceError"] as error:
                    require(index >= 12 and (error.code, error.status) == ("insufficient_margin", 409), "unexpected admission rejection")
                    outcomes.append({"account": index, "outcome": "business_rejection", "code": error.code, "status": error.status})
                else:
                    require(index < 12 and receipt["status"] == "OPEN" and D(receipt["reserved_margin"]) == D("10.04"), "admission result differs")
                    outcomes.append({"account": index, "outcome": "admission_committed", "reserved_margin": receipt["reserved_margin"]})
                quote_age(observed)
                data_bound(root, plan)
            result.update(outcomes=outcomes, admission_commits=12, business_rejections=4, quote_publication_wall_ns=quote_wall)
            write_new(directory/"financial.json", capture(exchange, False))
        elif stage == 3:
            before = json.loads((root/"phase-02"/"financial.json").read_text())
            exchange = exchange_at(root/"admission.sqlite3", api)
            after = capture(exchange, False)
            require(canonical(before) == canonical(after), "admission reopen changed schema or financial state")
            rows = after["tables"]
            require(len(rows["uta_orders"]) == 12 and not rows["uta_positions"] and not rows["uta_fills"], "admission counts differ")
            require(len(rows["ledger_events"]) == 16 and len(rows["ledger_postings"]) == 32, "admission ledger differs")
            for index in range(16):
                account = "admit-" + str(index)
                require(balance(after, account) == (1000 if index < 12 else 1), "admission cash changed")
                orders = [row for row in rows["uta_orders"] if row["account_id"] == account]
                require(len(orders) == (1 if index < 12 else 0), "rejected order persisted")
                require(all(row["status"] == "OPEN" and D(row["quantity"]) == 1 and D(row["filled_quantity"]) == 0
                    and D(row["limit_price"]) == 100 and D(row["fee_notional"]) == 0 and D(row["charged_fee"]) == 0
                    and row["reduce_only"] == 0 for row in orders), "open order/reserve inputs differ")
                version = next(row["version"] for row in rows["uta_accounts"] if row["account_id"] == account)
                require(version == (2 if index < 12 else 1), "rejected account version changed")
            result.update(reopened_orders_verified=12, absent_rejections_verified=4, customer_cash_total="12004", total_reserve="120.48", ledger_events=16, ledger_postings=32)
        elif stage == 4:
            exchange = exchange_at(root/"matching.sqlite3", api)
            matcher = api["Matcher"](exchange)
            result["sqlite"] = settings(exchange)
            quote(exchange, api)
            exchange.set_kill_switch(False)
            for account in ("buyer", "seller"):
                exchange.create_account(account)
                exchange.deposit(account, "synthetic-funding", "USD", D(1000000))
            for index in range(16):
                for account, quantity in (("buyer", D(1)), ("seller", D(-1))):
                    quote(exchange, api)
                    exchange.submit_order(account, "order-" + str(index), "BTC-PERP", quantity, D(100))
                    data_bound(root, plan)
            result["wall_setup_ns"] = perf_counter_ns() - started
            quote_started = perf_counter_ns()
            observed = quote(exchange, api)
            result["quote_before_profile_wall_ns"] = perf_counter_ns() - quote_started
            profile = Profile(directory, "service-risk.prof")
            for index in range(64):
                risk = profile.call(str(index), exchange.risk, "buyer" if index % 2 == 0 else "seller")
                require((D(risk["equity"]), D(risk["initial_margin"]), D(risk["maintenance_margin"]),
                    D(risk["open_order_margin"]), D(risk["available_margin"])) ==
                    (D(1000000), D(0), D(0), D("160.64"), D("999839.36")), "native risk differs")
                quote_age(observed)
            result.update(setup_admission_commits=32, native_service_risk_reports=64,
                native_risk_includes_connection_SQL_and_commit=True, quote_age_after_profile_us=quote_age(observed))
        elif stage == 5:
            exchange = exchange_at(root/"matching.sqlite3", api)
            matcher = api["Matcher"](exchange, initialize=False)
            result["sqlite"] = settings(exchange)
            quote_started = perf_counter_ns()
            observed = quote(exchange, api)
            result["quote_before_profile_wall_ns"] = perf_counter_ns() - quote_started
            result["wall_setup_ns"] = perf_counter_ns() - started
            profile = Profile(directory, "matching.prof")
            receipt = profile.call("match_once-8", matcher.match_once, "BTC-PERP", 8)
            require(receipt["confirmed_trades"] == 8 and len(receipt["trades"]) == 8, "fewer/more than8 returned trades")
            require(not receipt["cancelled_orders"] and not receipt["blocked"], "matching cancellation/block invalidates sample")
            require(len({row["trade_id"] for row in receipt["trades"]}) == 8, "duplicate returned trade")
            result.update(matching_receipt_after_commit=receipt, quote_age_after_profile_us=quote_age(observed))
            write_new(directory/"financial.json", capture(exchange, True))
        elif stage == 6:
            from uta.reconciliation import reconcile_exchange
            before = json.loads((root/"phase-05"/"financial.json").read_text())
            exchange = exchange_at(root/"matching.sqlite3", api)
            matcher = api["Matcher"](exchange, initialize=False)
            after = capture(exchange, True)
            require(canonical(before) == canonical(after), "matching reopen changed schema or financial rows")
            rows = after["tables"]
            require(len(rows["uta_matches"]) == 8 and len(rows["uta_fills"]) == 16, "match/fill count differs")
            require(len({row["trade_id"] for row in rows["uta_matches"]}) == 8, "duplicate stored trade")
            require(Counter(row["status"] for row in rows["uta_orders"]) == {"FILLED": 16, "OPEN": 16}, "order terminal states differ")
            require(len(rows["ledger_events"]) == 18 and len(rows["ledger_postings"]) == 36, "matching journal counts differ")
            require(len(rows["uta_positions"]) == 2, "unexpected position count")
            require(sum((F(D(row["fee"])) for row in rows["uta_fills"]), F()) == F(64, 100), "fee budget differs")
            require(all(D(row["realized_pnl"]) == 0 and D(row["price"]) == 100 and abs(D(row["quantity"])) == 1
                and D(row["fee"]) == D(".04") for row in rows["uta_fills"]), "fill finance differs")
            for account, sign in (("buyer", 1), ("seller", -1)):
                require(balance(after, account) == F(99999968, 100), "matched customer cash differs")
                position = next(row for row in rows["uta_positions"] if row["account_id"] == account)
                require(F(D(position["quantity"])) == sign * 8 and F(D(position["cost_basis"])) == sign * 800, "position quantity/cost differs")
                orders = [row for row in rows["uta_orders"] if row["account_id"] == account]
                require(len(orders) == 16, "per-account order count differs")
                for index in range(16):
                    order = next(row for row in orders if row["order_id"] == "order-" + str(index))
                    require(D(order["quantity"]) == sign and D(order["limit_price"]) == 100
                        and D(order["filled_quantity"]) == (sign if index < 8 else 0)
                        and order["status"] == ("FILLED" if index < 8 else "OPEN"), "per-order committed state differs")
            for index, row in enumerate(rows["uta_matches"]):
                require(row["buy_order_id"] == row["sell_order_id"] == "order-" + str(index), "price-time priority differs")
            with exchange.database.read_transaction() as connection:
                strict = matcher.verify(strict=True, connection=connection)
                decision = connection.execute("SELECT decision_id FROM uta_risk_decisions WHERE kind='FILL_CONFIRMED' ORDER BY decision_id LIMIT 1").fetchone()
            require((strict["matches"], strict["paired_fills"], strict["unpaired_fills"]) == (8, 16, 0), "strict matching closure differs")
            independent = reconcile_exchange(exchange)
            require(independent["status"] == "passed", "independent cashflow failed")
            replay = exchange.audit.replay(decision[0])
            require(replay["matches"] is True, "historical FILL replay differs")
            result.update(unique_verified_trades=8, verified_paired_fills=16, strict_matching=strict,
                independent_cashflow=independent, historical_fill_replay=replay,
                ledger_events=18, ledger_postings=36, total_fees="0.64")
        else:
            raise RuntimeError("unsupported phase")
        result["success"] = True
    finally:
        result["work_wall_ns"] = perf_counter_ns() - started
        if profile is not None:
            result["profile"] = profile.save()
        write_new(directory/"report.json", result)
    return result


def child(args):
    require(sys.stdin.buffer.read(1) == b"G", "missing owned-child start gate")
    plan = load_plan(args.plan, args.plan_sha256)
    root = Path(args.out)
    os.sched_setaffinity(0, set(plan["source_and_environment"]["target_cpu_affinity"]))
    require(sys.version_info[:3] == (3, 12, 14) and sqlite3.sqlite_version == "3.53.1", "runtime differs from frozen plan")
    before = source_pins()
    result = phase_work(args.child_stage, root, root/("phase-%02d" % args.child_stage), plan)
    require(before == source_pins(), "runtime source changed")
    origins = {name: str(Path(module.__file__).resolve()) for name, module in sys.modules.items()
               if (name == "uta" or name.startswith("uta.")) and getattr(module, "__file__", None)}
    require(all(Path(value).is_relative_to(REPO/"uta") for value in origins.values()), "loaded UTA origin differs")
    write_new(root/("phase-%02d" % args.child_stage)/"source-and-origins.json", {"pins": before, "loaded_origins": origins,
        "actual_cpu_affinity": sorted(os.sched_getaffinity(0)), "python": sys.version, "sqlite": sqlite3.sqlite_version})
    data_bound(root, plan)
    print(json.dumps({"event": "END_PHASE", "phase": args.child_stage, "success": result["success"]}), flush=True)
    return 0


def run_owned(argv, root, directory, phase, plan, host_deadline, raw_budget):
    captures = {name: open(directory/(name+".txt"), "xb") for name in ("stdout", "stderr")}
    started = monotonic()
    process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               cwd=REPO, env={**os.environ, "PYTHONHASHSEED": "0"})
    receipt = {"phase": phase, "argv": argv, "new_owned_child_pid": process.pid,
               "actual_exit_status": None, "timed_out": False, "raw_overflow": False}
    selector = selectors.DefaultSelector()
    try:
        require(process.pid not in PROTECTED, "protected child number; gate not released")
        write_new(directory/"invocation.json", receipt)
        for stream, name in ((process.stdout, "stdout"), (process.stderr, "stderr")):
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, name)
        process.stdin.write(b"G")
        process.stdin.close()
        deadline = min(started + 8, host_deadline)
        killed = False
        drain_deadline = None
        while selector.get_map() or process.poll() is None:
            now = monotonic()
            if now >= deadline and not killed:
                receipt["timed_out"] = True
                process.kill()
                killed = True
                drain_deadline = now + 1.5
            if drain_deadline is not None and now >= drain_deadline:
                break
            for key, _ in selector.select(.05):
                data = os.read(key.fileobj.fileno(), 65536)
                if not data:
                    selector.unregister(key.fileobj)
                    continue
                remaining = raw_budget[0]
                captures[key.data].write(data[:remaining])
                raw_budget[0] -= min(len(data), remaining)
                if len(data) > remaining and not killed:
                    receipt["raw_overflow"] = True
                    process.kill()
                    killed = True
                    drain_deadline = monotonic() + 1.5
        receipt["actual_exit_status"] = process.wait(timeout=max(.01, min(1.5, host_deadline-monotonic())))
        receipt["pipes_complete"] = not selector.get_map()
    finally:
        if process.stdin and not process.stdin.closed:
            process.stdin.close()
        if process.poll() is None and process.pid not in PROTECTED:
            process.kill()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        for stream in (process.stdout, process.stderr):
            if stream:
                stream.close()
        selector.close()
        for stream in captures.values():
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
        receipt["actual_wall_seconds"] = monotonic()-started
        write_new(directory/"completion.json", receipt)
    return receipt


def host(args):
    started = monotonic()
    plan = load_plan(args.plan, args.plan_sha256)
    require(str(Path(args.out)) == plan["namespace"]["private_new_root"], "namespace differs")
    require(not git("status", "--porcelain", "--untracked-files=all"), "controller checkout is dirty")
    root = Path(args.out)
    if not root.parent.exists():
        root.parent.mkdir(mode=0o700)
    require(stat.S_ISDIR(root.parent.lstat().st_mode) and stat.S_IMODE(root.parent.stat().st_mode) == 0o700
            and root.parent.stat().st_uid == os.geteuid(), "private parent is unsafe")
    root.mkdir(mode=0o700)
    pins = source_pins()
    context = {"financial_source_commit": BASELINE, "controller_commit": git("rev-parse", "HEAD"),
        "controller_sha256": sha256(Path(__file__).read_bytes()).hexdigest(), "plan_sha256": PLAN_SHA,
        "argv": sys.argv, "cwd": str(REPO), "python": sys.version, "sqlite": sqlite3.sqlite_version,
        "relevant_environment": {name: os.environ.get(name) for name in ("PYTHONPATH", "PYTHONHASHSEED", "PYTHONOPTIMIZE", "UTA_BENCH_SOURCE_ROOT", "TMPDIR", "LANG", "TZ")},
        "child_environment_override": {"PYTHONHASHSEED": "0"},
        "source_pins": pins, "other_teams_active": True,
        "actual_host_exit_status": None, "caller_exit_observation_required": True}
    write_new(root/"context.json", context)
    receipts = []
    success = False
    try:
        for phase in range(1, 7):
            require(monotonic() < started+55, "host sequence deadline exhausted")
            directory = root/("phase-%02d" % phase)
            directory.mkdir(mode=0o700)
            argv = [sys.executable, str(Path(__file__).resolve()), "--child-stage", str(phase),
                "--plan", str(Path(args.plan).resolve()), "--plan-sha256", PLAN_SHA, "--out", str(root)]
            receipt = run_owned(argv, root, directory, phase, plan, started+55, raw_budget)
            receipts.append(receipt)
            require(receipt["actual_exit_status"] == 0 and not receipt["timed_out"] and not receipt["raw_overflow"]
                    and receipt["pipes_complete"] and receipt["actual_wall_seconds"] <= 10, "phase failed/unknown; no next phase")
            data_bound(root, plan)
        require(pins == source_pins(), "runtime source changed during diagnostic")
        success = True
    finally:
        files = {str(path.relative_to(root)): {"bytes": path.stat().st_size,
                 "sha256": sha256(path.read_bytes()).hexdigest()} for path in sorted(root.rglob("*")) if path.is_file()}
        summary = {"status": "PASS_COMPONENT_ONLY" if success else "FAIL_OR_UNKNOWN",
            "financial_source_commit": BASELINE, "controller_commit": context["controller_commit"],
            "plan_sha256": PLAN_SHA, "actual_child_receipts": receipts,
            "outer_wall_before_seal_seconds": monotonic()-started,
            "actual_host_exit_status": None, "caller_exit_observation_required": True,
            "percentiles": None, "end_to_end_tps": None, "production_approved": False,
            "cumulative_profile_times_overlap_do_not_sum": True, "files_before_seal": files}
        write_new(root/"summary.json", summary)
        require(monotonic()-started <= 60, "total60s completion budget exceeded")
    print(json.dumps({"event": "END_COMPONENT_DIAGNOSTIC", "status": summary["status"],
        "wall_seconds": monotonic()-started, "outer_exit_status": None}), flush=True)
    return 0 if success else 1


raw_budget = [262144]


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--child-stage", type=int, choices=range(1, 7))
    args = parser.parse_args(argv)
    return child(args) if args.child_stage is not None else host(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)
