"""Durable, serialized UTA admission and settlement for linear USD contracts.

This is an internal order authority, not a venue adapter or matching engine.
Cancellation is final locally; it must not be interpreted as confirmation that
an order at an external venue was cancelled. Deposit and fill ingestion require
a trusted caller which has independently reconciled their external evidence.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, Context, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from hashlib import sha256
import json
import re
import sqlite3
from typing import Callable, Mapping

from .decision_audit import ADMISSION_CONTRACT, DecisionAudit
from .ledger import LedgerError, Posting
from .market import MarketSnapshot
from .market_cache import MAX_CACHE_CAPACITY as MAX_MARKET_CACHE_CAPACITY, MarketDecodeCache
from .models import RiskInputError
from .portfolio import LinearExposure, LoanAccount, PortfolioRules, calculate_cross_risk
from .products import AccountMode, ProductCatalog, ProductError, ProductKind
from .reserve_kernel import MAX_CAPACITY as MAX_RESERVE_CACHE_CAPACITY, ReserveInputs, ReserveKernel
from .storage import Database, DurableLedger


class ServiceError(ValueError):
    """A rejected operation with a stable API error code and HTTP status."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.status = code, status


_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}\Z", re.ASCII)
_ZERO = Decimal(0)
_MAX_INPUT = Decimal("1000000000000")
_LIVE = ("OPEN", "PARTIALLY_FILLED")


def _name(value: str, field: str) -> str:
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        raise ServiceError("invalid_input", f"{field} must be a bounded ASCII identifier")
    return value


def _amount(value: Decimal, field: str, *, positive: bool = False,
            nonzero: bool = False) -> Decimal:
    if (not isinstance(value, Decimal) or not value.is_finite()
            or len(value.as_tuple().digits) > 32
            or not -8 <= value.as_tuple().exponent <= 12
            or value.copy_abs() > _MAX_INPUT):
        raise ServiceError("invalid_input", f"{field} requires a finite Decimal, at most 8 fractional digits and magnitude 1e12")
    if positive and value <= 0 or nonzero and value == 0:
        raise ServiceError("invalid_input", f"{field} must be {'positive' if positive else 'nonzero'}")
    return value


def _text(value: Decimal) -> str:
    if not value:
        return "0"
    result = format(value, "f")
    return result.rstrip("0").rstrip(".") if "." in result else result


def _exact(value: Fraction | int) -> Decimal:
    value = Fraction(value)
    denominator, twos, fives = value.denominator, 0, 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        raise ServiceError("precision_error", "financial amount is not a terminating decimal", 409)
    scale = max(twos, fives)
    coefficient = value.numerator * 2 ** (scale - twos) * 5 ** (scale - fives)
    return Decimal((int(coefficient < 0), tuple(map(int, str(abs(coefficient)))), -scale))


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _key(kind: str, *parts: str) -> str:
    return kind + ":" + sha256(_json(parts).encode()).hexdigest()


class ExchangeService:
    """Single-database transaction boundary for accounts, orders and ledger.

    All writers, including independently constructed service instances, acquire
    SQLite's write lock before observing risk. The database is a single-node
    authority and must live on a local filesystem. It is not an HA consensus
    system. The global halt starts enabled and survives process restarts.
    """

    # Read-only reconciliation copies the native service without constructing
    # financial state. Keep copy's list cache inside the original definition.
    __slotnames__ = []

    @property
    def product_catalog(self) -> ProductCatalog | None:
        return self._product_catalog

    @property
    def portfolio_rules(self) -> PortfolioRules | None:
        return self._portfolio_rules

    def __init__(self, database: Database, scales: Mapping[str, int], *,
                 max_price_age: timedelta = timedelta(seconds=5),
                 clock: Callable[[], datetime] | None = None,
                 fee_rate: Decimal = Decimal("0.0004"),
                 product_catalog: ProductCatalog | None = None,
                 portfolio_rules: PortfolioRules | None = None,
                 reserve_cache_size: int = 0,
                 market_cache_size: int = 0,
                 decision_audit: bool = False,
                 _startup=None,
                 _existing_connection=None):
        if _startup is not None and _existing_connection is not None:
            raise ServiceError("invalid_configuration", "existing construction cannot join owned startup")
        if _startup is not None:
            from .startup import _OwnedStartup
            if type(_startup) is not _OwnedStartup:
                raise ServiceError("invalid_configuration", "invalid internal startup context")
            _startup.require_database(database)
        if type(decision_audit) is not bool:
            raise ServiceError("invalid_configuration", "decision_audit must be a bool")
        if _startup is not None:
            _startup.require_trading_schema(database, decision_audit)
        if type(reserve_cache_size) is not int or not 0 <= reserve_cache_size <= MAX_RESERVE_CACHE_CAPACITY:
            raise ServiceError("invalid_configuration", "reserve_cache_size must be an integer from 0 through 65536")
        if type(market_cache_size) is not int or not 0 <= market_cache_size <= MAX_MARKET_CACHE_CAPACITY:
            raise ServiceError("invalid_configuration", "market_cache_size must be an integer from 0 through 64")
        if (product_catalog is None) != (portfolio_rules is None):
            raise ServiceError("invalid_configuration", "product_catalog and portfolio_rules must be configured together")
        if product_catalog is not None and (not isinstance(product_catalog, ProductCatalog) or not isinstance(portfolio_rules, PortfolioRules)):
            raise ServiceError("invalid_configuration", "catalog and margin policy require validated model types")
        if product_catalog is not None:
            usd_rule = portfolio_rules.collaterals.get("USD")
            if product_catalog.settlement_asset != "USD" or usd_rule is None or any(tier.factor != 1 for tier in usd_rule.tiers):
                raise ServiceError("invalid_configuration", "phase1 requires fixed USD settlement and undiscounted USD collateral")
        if "USD" not in scales or type(scales["USD"]) is not int or not 2 <= scales["USD"] <= 8:
            raise ServiceError("invalid_configuration", "USD scale must be an integer from 2 through 8")
        if (not isinstance(max_price_age, timedelta) or max_price_age <= timedelta(0)
                or max_price_age > timedelta(minutes=5)):
            raise ServiceError("invalid_configuration", "max_price_age must be positive and at most five minutes")
        _amount(fee_rate, "fee_rate")
        if not _ZERO <= fee_rate <= Decimal("0.01"):
            raise ServiceError("invalid_configuration", "fee_rate must be between zero and 0.01")
        self.database = database
        self.audit = DecisionAudit(database) if decision_audit else None
        self._reserve_kernel = ReserveKernel(reserve_cache_size)
        self._market_decode_cache = MarketDecodeCache(market_cache_size)
        self._product_catalog, self._portfolio_rules = product_catalog, portfolio_rules
        self.scales = dict(scales)
        if _existing_connection is not None:
            from .writer_fence import _assert_existing_read_joinable
            from .existing_services import _verify_exchange_schema, _verify_exchange_configuration
            _assert_existing_read_joinable(database, _existing_connection)
            self.ledger = DurableLedger(database, scales, _existing_connection=_existing_connection)
            self.max_price_age, self.fee_rate = max_price_age, fee_rate
            self.clock = clock or (lambda: datetime.now(timezone.utc))
            _verify_exchange_schema(_existing_connection, self._schema_statements(), decision_audit)
            policy = _json({"fee_rate": _text(fee_rate), "usd_scale": scales["USD"],
                            "max_price_age_us": max_price_age // timedelta(microseconds=1), "order_precision": 8})
            risk_policy = _json({"mode": "legacy_reference"} if product_catalog is None else {
                "mode": "phase1_cross", "catalog": json.loads(product_catalog.to_json()),
                "rules": json.loads(portfolio_rules.to_json()),
            })
            _verify_exchange_configuration(self, _existing_connection, policy, risk_policy)
            return
        # The research simulator uses different uta_accounts/uta_events schemas.
        # Claim compatible storage before DurableLedger can create any tables.
        with database.transaction() as connection:
            self._claim_authority(connection)
        self.ledger = DurableLedger(database, scales)
        self.max_price_age, self.fee_rate = max_price_age, fee_rate
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        if _startup is not None:
            # Private managed initialization has exclusive financial actor
            # ownership. Short schema writes finish before full RO replay, so
            # lease-control renewal is not blocked by historical verification.
            with database.transaction() as connection:
                self._schema(connection, audit_required=decision_audit)
            _startup.prepare_schema(self)
            _startup.verify_ledger(self)
        with database.transaction() as connection:
            if _startup is None:
                self._schema(connection, audit_required=decision_audit)
                # Public/reference startup retains complete atomic verification.
                self.ledger.verify(connection=connection)
            else:
                _startup.require_ledger(self)
            policy = _json({"fee_rate": _text(fee_rate), "usd_scale": scales["USD"],
                            "max_price_age_us": max_price_age // timedelta(microseconds=1),
                            "order_precision": 8})
            previous = connection.execute("SELECT value FROM uta_config WHERE key='policy'").fetchone()
            if previous is not None and previous["value"] != policy:
                raise ServiceError("configuration_conflict", "persisted trading policy differs from configured policy", 409)
            connection.execute("INSERT OR IGNORE INTO uta_config VALUES ('policy',?)", (policy,))
            risk_policy = _json({"mode": "legacy_reference"} if product_catalog is None else {
                "mode": "phase1_cross", "catalog": json.loads(product_catalog.to_json()),
                "rules": json.loads(portfolio_rules.to_json()),
            })
            previous_risk = connection.execute("SELECT value FROM uta_config WHERE key='risk_policy'").fetchone()
            if previous_risk is not None and previous_risk["value"] != risk_policy:
                raise ServiceError("configuration_conflict", "persisted product or portfolio policy differs; implicit downgrade and rule changes are forbidden", 409)
            if previous_risk is None and product_catalog is not None:
                existing = connection.execute("SELECT 1 FROM uta_positions UNION SELECT 1 FROM uta_orders UNION SELECT 1 FROM uta_liabilities LIMIT 1").fetchone()
                if existing is not None:
                    raise ServiceError("configuration_conflict", "existing legacy financial state requires an explicit policy migration", 409)
            connection.execute("INSERT OR IGNORE INTO uta_config VALUES ('risk_policy',?)", (risk_policy,))
            connection.execute("INSERT OR IGNORE INTO uta_config VALUES ('halted','true')")
            if self.audit is not None:
                self.audit.install(connection, policy=self.audit.policy(self), recorded_at=self._now().isoformat())

    @staticmethod
    def _claim_authority(connection: sqlite3.Connection) -> None:
        expected = {"uta_accounts": {"account_id", "version"},
                    "uta_events": {"sequence", "event_type", "account_id", "payload", "created_at"},
                    "uta_authority": {"singleton", "kind"}}
        existing = {row["name"]: row["type"] for row in connection.execute(
            "SELECT name,type FROM sqlite_master WHERE name IN ('uta_accounts','uta_events','uta_authority')")}
        for table, kind in existing.items():
            columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
            if kind != "table" or columns != expected[table]:
                raise ServiceError("wrong_authority", "database is not a compatible exchange authority; use a separate research database", 409)
        if "uta_authority" in existing:
            rows = connection.execute("SELECT singleton,kind FROM uta_authority").fetchall()
            if len(rows) != 1 or rows[0]["singleton"] != 1 or rows[0]["kind"] != "exchange":
                raise ServiceError("wrong_authority", "database belongs to another authority", 409)
        else:
            connection.execute("CREATE TABLE uta_authority (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
                               "kind TEXT NOT NULL CHECK(kind IN ('exchange','research')))")
            connection.execute("INSERT INTO uta_authority VALUES (1,'exchange')")

    @staticmethod
    def _schema_statements() -> tuple[str, ...]:
        return (
            "CREATE TABLE IF NOT EXISTS uta_schema (version INTEGER NOT NULL)",
            "CREATE TABLE IF NOT EXISTS uta_config (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS uta_accounts (account_id TEXT PRIMARY KEY, version INTEGER NOT NULL CHECK(version >= 0))",
            "CREATE TABLE IF NOT EXISTS uta_market (singleton INTEGER PRIMARY KEY CHECK(singleton=1), payload TEXT NOT NULL)",
            """CREATE TABLE IF NOT EXISTS uta_positions (
                account_id TEXT NOT NULL REFERENCES uta_accounts(account_id), symbol TEXT NOT NULL,
                quantity TEXT NOT NULL, cost_basis TEXT NOT NULL,
                PRIMARY KEY (account_id,symbol))""",
            """CREATE TABLE IF NOT EXISTS uta_liabilities (
                account_id TEXT NOT NULL REFERENCES uta_accounts(account_id), asset TEXT NOT NULL,
                principal TEXT NOT NULL, interest TEXT NOT NULL,
                PRIMARY KEY(account_id,asset))""",
            """CREATE TABLE IF NOT EXISTS uta_orders (
                account_id TEXT NOT NULL REFERENCES uta_accounts(account_id), order_id TEXT NOT NULL,
                symbol TEXT NOT NULL, quantity TEXT NOT NULL, limit_price TEXT NOT NULL,
                reduce_only INTEGER NOT NULL CHECK(reduce_only IN (0,1)),
                filled_quantity TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('OPEN','PARTIALLY_FILLED','FILLED','CANCELLED')),
                version INTEGER NOT NULL, created_at TEXT NOT NULL,
                PRIMARY KEY(account_id,order_id))""",
            """CREATE TABLE IF NOT EXISTS uta_liquidation_accounts (
                account_id TEXT PRIMARY KEY REFERENCES uta_accounts(account_id),
                state TEXT NOT NULL CHECK(state IN ('NORMAL','LIQUIDATING','BANKRUPT','BLOCKED')),
                cycle INTEGER NOT NULL, revision INTEGER NOT NULL,
                plan_market_version INTEGER, plan_position_digest TEXT)""",
            """CREATE TABLE IF NOT EXISTS uta_deposits (
                account_id TEXT NOT NULL REFERENCES uta_accounts(account_id), event_id TEXT NOT NULL,
                asset TEXT NOT NULL, amount TEXT NOT NULL, PRIMARY KEY(account_id,event_id))""",
            """CREATE TABLE IF NOT EXISTS uta_fills (
                account_id TEXT NOT NULL, fill_id TEXT NOT NULL, order_id TEXT NOT NULL,
                quantity TEXT NOT NULL, price TEXT NOT NULL, realized_pnl TEXT NOT NULL, fee TEXT NOT NULL,
                PRIMARY KEY(account_id,fill_id), FOREIGN KEY(account_id,order_id) REFERENCES uta_orders(account_id,order_id))""",
            """CREATE TABLE IF NOT EXISTS uta_events (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT, event_type TEXT NOT NULL,
                account_id TEXT, payload TEXT NOT NULL, created_at TEXT NOT NULL)""",
            "CREATE INDEX IF NOT EXISTS uta_orders_live ON uta_orders(account_id,status)",
            "CREATE TRIGGER IF NOT EXISTS uta_events_no_update BEFORE UPDATE ON uta_events BEGIN SELECT RAISE(ABORT,'events are immutable'); END",
            "CREATE TRIGGER IF NOT EXISTS uta_events_no_delete BEFORE DELETE ON uta_events BEGIN SELECT RAISE(ABORT,'events are immutable'); END",
        )

    @staticmethod
    def _schema(connection: sqlite3.Connection, *, audit_required: bool = False) -> None:
        for statement in ExchangeService._schema_statements():
            connection.execute(statement)
        rows = connection.execute("SELECT version FROM uta_schema").fetchall()
        if not rows:
            connection.execute("INSERT INTO uta_schema VALUES (1)")
        elif len(rows) != 1 or rows[0]["version"] not in ((1, 2, 3) if audit_required else (1, 2)):
            raise ServiceError("schema_version", "unsupported trading schema version", 503)
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(uta_orders)")}
        if "fee_notional" not in columns:
            connection.execute("ALTER TABLE uta_orders ADD COLUMN fee_notional TEXT NOT NULL DEFAULT '0'")
            connection.execute("ALTER TABLE uta_orders ADD COLUMN charged_fee TEXT NOT NULL DEFAULT '0'")
            totals = {}
            for fill in connection.execute("SELECT account_id,order_id,quantity,price,fee FROM uta_fills"):
                key = fill["account_id"], fill["order_id"]
                notional, charged = totals.get(key, (Fraction(0), Fraction(0)))
                totals[key] = (notional + abs(Fraction(Decimal(fill["quantity"]))) * Fraction(Decimal(fill["price"])),
                               charged + Fraction(Decimal(fill["fee"])))
            for (account_id, order_id), (notional, charged) in totals.items():
                connection.execute("UPDATE uta_orders SET fee_notional=?,charged_fee=? WHERE account_id=? AND order_id=?",
                                   (_text(_exact(notional)), _text(_exact(charged)), account_id, order_id))
        if not rows or rows[0]["version"] != 3:
            connection.execute("UPDATE uta_schema SET version=2")

    @contextmanager
    def _transaction(self):
        try:
            with self.database.transaction() as connection:
                yield connection
        except LedgerError as exc:
            raise ServiceError("ledger_rejected", str(exc), 409) from exc
        except sqlite3.OperationalError as exc:
            raise ServiceError("storage_unavailable", "storage transaction could not complete", 503) from exc

    def _now(self) -> datetime:
        value = self.clock()
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ServiceError("invalid_clock", "service clock must return a timezone-aware datetime", 503)
        return value.astimezone(timezone.utc)

    def _event(self, connection, kind: str, account_id: str | None, payload: dict) -> None:
        connection.execute("INSERT INTO uta_events(event_type,account_id,payload,created_at) VALUES (?,?,?,?)",
                           (kind, account_id, _json(payload), self._now().isoformat()))

    @staticmethod
    def _customer(account_id: str) -> str:
        return "customer:" + account_id

    def _policy_versions(self) -> dict:
        if self.product_catalog is None:
            return {"risk_mode": "legacy_reference"}
        return {"risk_mode": "phase1_cross", "rule_id": self.portfolio_rules.rule_id,
                "rule_version": self.portfolio_rules.version, "catalog_version": self.product_catalog.version}

    @staticmethod
    def _halted(connection) -> bool:
        row = connection.execute("SELECT value FROM uta_config WHERE key='halted'").fetchone()
        if row is None or row["value"] not in ("true", "false"):
            raise ServiceError("configuration_corrupt", "kill switch configuration is missing or invalid", 503)
        return row["value"] != "false"

    def _validate_policy_market(self, market: MarketSnapshot) -> None:
        if self.product_catalog is None:
            return
        for asset in self.portfolio_rules.borrow_limits:
            if asset not in market.assets:
                raise ServiceError("market_incomplete", "configured borrow quotes require a price for every borrowable asset", 503)
        for symbol, product in self.product_catalog.products.items():
            if product.kind is not ProductKind.LINEAR_PERPETUAL or symbol not in market.instruments:
                continue
            margin = self.portfolio_rules.linear_margin.get(product.risk_tier)
            spec = market.instruments[symbol]
            if margin is None:
                raise ServiceError("invalid_configuration", "catalog risk tier has no configured linear margin rule", 503)
            if (spec.initial_margin_rate, spec.maintenance_margin_rate) != (margin.initial_margin_rate, margin.maintenance_margin_rate):
                raise ServiceError("margin_rule_conflict", "market margin rates conflict with the authoritative versioned portfolio rules", 409)

    def _check_product(self, symbol: str, quantity: Decimal, price: Decimal, *,
                       reduce_only: bool, partial_fill: bool = False) -> None:
        if self.product_catalog is None:
            return
        try:
            product = self.product_catalog.require_supported(symbol, mode=AccountMode.CROSS, reduce_only=reduce_only)
            if product.kind is not ProductKind.LINEAR_PERPETUAL:
                raise ServiceError("unsupported_product", "the perpetual execution path accepts only linear perpetual products", 409)
            if product.multiplier != 1:
                raise ServiceError("unsupported_multiplier", "perpetual settlement currently requires multiplier one", 409)
            if partial_fill:
                if (Fraction(quantity) / Fraction(product.quantity_step)).denominator != 1:
                    raise ProductError("quantity_step_violation")
                if (Fraction(price) / Fraction(product.price_tick)).denominator != 1:
                    raise ProductError("price_tick_violation")
            else:
                self.product_catalog.check_order(symbol, quantity, price, mode=AccountMode.CROSS, reduce_only=reduce_only)
        except RiskInputError as exc:
            raise ServiceError("product_rejected", str(exc), 409) from exc

    def _locked_assets(self, connection, account_id: str) -> dict[str, Decimal]:
        """Shared spot cash locks; absent optional spot schema means no locks."""
        exists = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='uta_spot_orders'").fetchone()
        if exists is None:
            return {}
        totals = {}
        for row in connection.execute("SELECT reserved_asset,reserved_amount FROM uta_spot_orders WHERE account_id=? AND status IN ('OPEN','PARTIALLY_FILLED')", (account_id,)):
            value = Fraction(Decimal(row["reserved_amount"]))
            if value < 0:
                raise ServiceError("storage_corrupt", "negative spot lock", 503)
            totals[row["reserved_asset"]] = totals.get(row["reserved_asset"], Fraction(0)) + value
        return {asset: _exact(value) for asset, value in totals.items() if value}

    def _available_asset(self, connection, account_id: str, asset: str) -> Decimal:
        """Settled cash available to debit after shared spot order locks.

        Perpetual order margin is a reporting-currency constraint and callers
        must additionally check projected account risk before a cash debit.
        """
        cash = self.ledger.balance(self._customer(account_id), asset, connection=connection)
        return _exact(Fraction(cash) - Fraction(self._locked_assets(connection, account_id).get(asset, _ZERO)))

    @staticmethod
    def _require_account(connection, account_id: str):
        row = connection.execute("SELECT * FROM uta_accounts WHERE account_id=?", (account_id,)).fetchone()
        if row is None:
            raise ServiceError("account_not_found", "unknown account", 404)
        return row

    @staticmethod
    def _bump(connection, account_id: str) -> int:
        connection.execute("UPDATE uta_accounts SET version=version+1 WHERE account_id=?", (account_id,))
        return connection.execute("SELECT version FROM uta_accounts WHERE account_id=?", (account_id,)).fetchone()["version"]

    def _market(self, connection, *, fresh: bool = True) -> MarketSnapshot:
        row = connection.execute("SELECT payload FROM uta_market WHERE singleton=1").fetchone()
        if row is None:
            raise ServiceError("market_unavailable", "no trusted market snapshot has been published", 503)
        try:
            snapshot = self._market_decode_cache.parse(row["payload"])
            if fresh:
                snapshot.validate(now=self._now(), max_age=self.max_price_age)
            self._validate_policy_market(snapshot)
            if self.audit is not None:
                self.audit.market_ref(connection, snapshot)
            return snapshot
        except RiskInputError as exc:
            raise ServiceError("market_unavailable", "trusted market snapshot is invalid or stale", 503) from exc

    def _rounded(self, value: Fraction, *, ceiling: bool = False) -> Decimal:
        units = value * 10 ** self.scales["USD"]
        integer = -((-units.numerator) // units.denominator) if ceiling else units.numerator // units.denominator
        return Decimal((int(integer < 0), tuple(map(int, str(abs(integer)))), -self.scales["USD"]))

    def _fee(self, quantity: Decimal, price: Decimal) -> Decimal:
        return self._rounded(abs(Fraction(quantity)) * Fraction(price) * Fraction(self.fee_rate), ceiling=True)

    def _fill_fee(self, connection, account_id: str, order_id: str,
                  quantity: Decimal, price: Decimal) -> Decimal:
        order = connection.execute("SELECT fee_notional,charged_fee FROM uta_orders WHERE account_id=? AND order_id=?", (account_id, order_id)).fetchone()
        notional = Fraction(Decimal(order["fee_notional"])) + abs(Fraction(quantity)) * Fraction(price)
        charged = Fraction(Decimal(order["charged_fee"]))
        # Rounding applies to cumulative order notional, making the total fee
        # invariant to fragmentation into microscopic partial executions.
        return _exact(Fraction(self._rounded(notional * Fraction(self.fee_rate), ceiling=True)) - charged)

    def _positions(self, connection, account_id: str) -> dict:
        return {row["symbol"]: (Decimal(row["quantity"]), Decimal(row["cost_basis"]))
                for row in connection.execute("SELECT * FROM uta_positions WHERE account_id=? ORDER BY symbol", (account_id,))}

    @staticmethod
    def _live_orders(connection, account_id: str):
        return connection.execute("SELECT * FROM uta_orders WHERE account_id=? AND status IN ('OPEN','PARTIALLY_FILLED') ORDER BY rowid", (account_id,)).fetchall()

    def market_cache_stats(self) -> dict:
        return self._market_decode_cache.stats()

    def clear_market_cache(self, *, reset_stats: bool = False) -> None:
        self._market_decode_cache.clear(reset_stats=reset_stats)

    def reserve_cache_stats(self) -> dict:
        return self._reserve_kernel.stats()

    def clear_reserve_cache(self, *, reset_stats: bool = False) -> None:
        self._reserve_kernel.clear(reset_stats=reset_stats)

    def _reserve(self, order, market: MarketSnapshot) -> Decimal:
        if self._reserve_kernel.capacity == 0:
            return self._reserve_reference(order, market)
        # Resolve authoritative row values and product rules before every hit.
        # No account/order/version lookup can substitute for these inputs.
        quantity = Decimal(order["quantity"])
        filled = Decimal(order["filled_quantity"])
        try:
            spec = market.instruments[order["symbol"]]
        except KeyError as exc:
            raise ServiceError("market_incomplete", "missing instrument for an outstanding order", 503) from exc
        im_rate = spec.initial_margin_rate
        if self.product_catalog is not None:
            try:
                product = self.product_catalog.require_risk_supported(order["symbol"])
                if product.kind is not ProductKind.LINEAR_PERPETUAL or product.multiplier != 1:
                    raise ServiceError("unsupported_product", "stored perpetual order has an unsupported contract definition", 503)
                im_rate = self.portfolio_rules.linear_margin[product.risk_tier].initial_margin_rate
            except (RiskInputError, KeyError) as exc:
                raise ServiceError("risk_unavailable", "outstanding order has no supported configured margin rule", 503) from exc
        return self._reserve_kernel.calculate(ReserveInputs(
            quantity=quantity, filled_quantity=filled,
            limit_price=Decimal(order["limit_price"]), mark_price=spec.mark_price,
            reduce_only=bool(order["reduce_only"]), initial_margin_rate=im_rate,
            fee_notional=Decimal(order["fee_notional"]) if "fee_notional" in order.keys() else _ZERO,
            charged_fee=Decimal(order["charged_fee"]) if "charged_fee" in order.keys() else _ZERO,
            fee_rate=self.fee_rate, usd_scale=self.scales["USD"],
        ))

    def _reserve_reference(self, order, market: MarketSnapshot) -> Decimal:
        """Original uncached Fraction formula, retained for same-source A/B."""
        remaining = Fraction(Decimal(order["quantity"])) - Fraction(Decimal(order["filled_quantity"]))
        try:
            spec = market.instruments[order["symbol"]]
        except KeyError as exc:
            raise ServiceError("market_incomplete", "missing instrument for an outstanding order", 503) from exc
        mark, limit = Fraction(spec.mark_price), Fraction(Decimal(order["limit_price"]))
        loss = max(Fraction(0), remaining * (limit - mark))
        im_rate = spec.initial_margin_rate
        if self.product_catalog is not None:
            try:
                product = self.product_catalog.require_risk_supported(order["symbol"])
                if product.kind is not ProductKind.LINEAR_PERPETUAL or product.multiplier != 1:
                    raise ServiceError("unsupported_product", "stored perpetual order has an unsupported contract definition", 503)
                im_rate = self.portfolio_rules.linear_margin[product.risk_tier].initial_margin_rate
            except (RiskInputError, KeyError) as exc:
                raise ServiceError("risk_unavailable", "outstanding order has no supported configured margin rule", 503) from exc
        im = Fraction(0) if order["reduce_only"] else abs(remaining) * max(mark, limit) * Fraction(im_rate)
        previous_notional = Fraction(Decimal(order["fee_notional"])) if "fee_notional" in order.keys() else Fraction(0)
        charged = Fraction(Decimal(order["charged_fee"])) if "charged_fee" in order.keys() else Fraction(0)
        # Charge one cumulative ceiling, including the already-paid rounding
        # residue, so safe partial executions do not reserve the same cent twice.
        fee = Fraction(self._rounded((previous_notional + abs(remaining) * limit) * Fraction(self.fee_rate), ceiling=True)) - charged
        return _exact(im + loss + fee)

    def _risk(self, connection, account_id: str, market: MarketSnapshot, *,
              positions: dict | None = None, balance_delta: Decimal = _ZERO,
              reserve_exclude: str | None = None) -> dict:
        balances = {asset: self.ledger.balance(self._customer(account_id), asset, connection=connection)
                    for asset in self.scales}
        balances["USD"] = _exact(Fraction(balances["USD"]) + Fraction(balance_delta))
        frozen = self._locked_assets(connection, account_id)
        if self.product_catalog is not None:
            self._validate_policy_market(market)
            liabilities = list(connection.execute("SELECT asset,principal,interest FROM uta_liabilities WHERE account_id=?", (account_id,)))
            reserve = sum((Fraction(self._reserve(order, market)) for order in self._live_orders(connection, account_id)
                           if order["order_id"] != reserve_exclude), Fraction(0))
            try:
                account = LoanAccount(
                    gross_assets={asset: amount for asset, amount in balances.items() if amount > 0},
                    principal={row["asset"]: Decimal(row["principal"]) for row in liabilities if Decimal(row["principal"])},
                    interest={row["asset"]: Decimal(row["interest"]) for row in liabilities if Decimal(row["interest"])},
                    frozen_assets=frozen,
                    positions={symbol: LinearExposure(symbol, quantity, cost)
                               for symbol, (quantity, cost) in (self._positions(connection, account_id) if positions is None else positions).items()},
                    order_margin=_exact(reserve), mode=AccountMode.CROSS,
                    cash_deficits={asset: amount.copy_abs() for asset, amount in balances.items() if amount < 0},
                )
                calculated = calculate_cross_risk(account, market, self.product_catalog, self.portfolio_rules,
                                                   now=self._now(), max_age=self.max_price_age)
            except RiskInputError as exc:
                raise ServiceError("risk_unavailable", str(exc), 503) from exc
            equity, mm = Fraction(calculated.risk_equity), Fraction(calculated.maintenance_margin)
            with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
                ratio = _text(Decimal(equity.numerator * mm.denominator) / Decimal(equity.denominator * mm.numerator)) if mm else None
            result = {name: _text(getattr(calculated, name)) for name in (
                "accounting_equity", "collateral_value", "risk_equity", "loan_value", "principal_value", "interest_value",
                "cash_deficit_value", "debt_value", "unrealized_pnl", "frozen_value", "initial_margin", "maintenance_margin", "available_margin")}
            result.update(account_version=self._require_account(connection, account_id)["version"],
                          equity=result["risk_equity"], open_order_margin=_text(calculated.order_margin),
                          margin_ratio=ratio, market_version=market.version, observed_at=market.observed_at.isoformat(),
                          market_id=calculated.market_id, borrowable={asset: _text(amount) for asset, amount in calculated.borrowable.items()},
                          status=calculated.status, **self._policy_versions())
            return result
        equity = Fraction(0)
        for asset, balance in balances.items():
            if not balance:
                continue
            if asset not in market.assets:
                raise ServiceError("market_incomplete", "missing collateral specification for account balance", 503)
            spec = market.assets[asset]
            equity += Fraction(balance) * Fraction(spec.price) * (Fraction(spec.collateral_factor) if balance > 0 else 1)
        for asset, amount in frozen.items():
            if asset not in market.assets or amount > max(balances.get(asset, _ZERO), _ZERO):
                raise ServiceError("risk_unavailable", "spot locks exceed priced account assets", 503)
            spec = market.assets[asset]
            equity -= Fraction(amount) * Fraction(spec.price) * Fraction(spec.collateral_factor)
        for debt in connection.execute("SELECT asset,principal,interest FROM uta_liabilities WHERE account_id=?", (account_id,)):
            total = Fraction(Decimal(debt["principal"])) + Fraction(Decimal(debt["interest"]))
            if total:
                if debt["asset"] not in market.assets:
                    raise ServiceError("market_incomplete", "missing asset specification for gross liability", 503)
                equity -= total * Fraction(market.assets[debt["asset"]].price)
        im, mm = Fraction(0), Fraction(0)
        for symbol, (quantity, cost) in (self._positions(connection, account_id) if positions is None else positions).items():
            if symbol not in market.instruments:
                raise ServiceError("market_incomplete", "missing instrument specification for account position", 503)
            spec = market.instruments[symbol]
            equity += Fraction(quantity) * Fraction(spec.mark_price) - Fraction(cost)
            notional = abs(Fraction(quantity)) * Fraction(spec.mark_price)
            im += notional * Fraction(spec.initial_margin_rate)
            mm += notional * Fraction(spec.maintenance_margin_rate)
        reserve = sum((Fraction(self._reserve(order, market)) for order in self._live_orders(connection, account_id)
                       if order["order_id"] != reserve_exclude), Fraction(0))
        with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
            ratio = _text(Decimal(equity.numerator * mm.denominator) / Decimal(equity.denominator * mm.numerator)) if mm else None
        account_version = self._require_account(connection, account_id)["version"]
        return {"account_version": account_version, "equity": _text(_exact(equity)), "initial_margin": _text(_exact(im)),
                "maintenance_margin": _text(_exact(mm)), "open_order_margin": _text(_exact(reserve)),
                "available_margin": _text(_exact(equity - im - reserve)), "margin_ratio": ratio,
                "market_version": market.version, "observed_at": market.observed_at.isoformat(), **self._policy_versions()}

    def _order(self, row, market: MarketSnapshot | None = None) -> dict:
        result = {key: row[key] for key in ("account_id", "order_id", "symbol", "quantity", "limit_price",
                                           "filled_quantity", "status", "version", "created_at")}
        result["reduce_only"] = bool(row["reduce_only"])
        result["reserved_margin"] = _text(self._reserve(row, market)) if market is not None and row["status"] in _LIVE else "0"
        result.update(self._policy_versions())
        if "admission_decision_id" in row.keys():
            result["decision_id"] = row["admission_decision_id"]
            result["decision_evidence"] = "recorded" if row["admission_decision_id"] else "legacy_missing"
        return result

    def _audit_state(self, connection, account_id: str) -> dict:
        """Complete valuation inputs, read in the financial transaction."""
        state = connection.execute("SELECT * FROM uta_liquidation_accounts WHERE account_id=?", (account_id,)).fetchone()
        return {"version": self._require_account(connection, account_id)["version"],
                "balances": {asset: _text(self.ledger.balance(self._customer(account_id), asset, connection=connection)) for asset in self.scales},
                "frozen_assets": {asset: _text(value) for asset, value in self._locked_assets(connection, account_id).items()},
                "positions": {symbol: {"quantity": _text(quantity), "cost_basis": _text(cost)}
                              for symbol, (quantity, cost) in self._positions(connection, account_id).items()},
                "liabilities": [dict(row) for row in connection.execute("SELECT asset,principal,interest FROM uta_liabilities WHERE account_id=? ORDER BY asset", (account_id,))],
                "orders": [dict(row) for row in self._live_orders(connection, account_id)],
                "halted": self._halted(connection), "liquidation_state": dict(state) if state else None}

    def _account(self, connection, account_id: str) -> dict:
        row = self._require_account(connection, account_id)
        balances = {asset: _text(self.ledger.balance(self._customer(account_id), asset, connection=connection)) for asset in sorted(self.scales)}
        positions = {}
        for symbol, (quantity, cost) in self._positions(connection, account_id).items():
            with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
                entry = cost / quantity
            positions[symbol] = {"quantity": _text(quantity), "entry_price": _text(entry), "cost_basis": _text(cost)}
        reserve = Fraction(0)
        if self._live_orders(connection, account_id):
            market = self._market(connection, fresh=False)
            reserve = sum((Fraction(self._reserve(order, market)) for order in self._live_orders(connection, account_id)), Fraction(0))
        return {"account_id": account_id, "version": row["version"], "balances": balances,
                "positions": positions, "open_order_margin": _text(_exact(reserve)),
                "liabilities": {debt["asset"]: {"principal": debt["principal"], "interest": debt["interest"],
                                               "total": _text(_exact(Fraction(Decimal(debt["principal"])) + Fraction(Decimal(debt["interest"]))))}
                                for debt in connection.execute("SELECT asset,principal,interest FROM uta_liabilities WHERE account_id=? ORDER BY asset", (account_id,))}}

    def create_account(self, account_id: str) -> dict:
        _name(account_id, "account_id")
        with self._transaction() as connection:
            if connection.execute("SELECT 1 FROM uta_accounts WHERE account_id=?", (account_id,)).fetchone() is None:
                connection.execute("INSERT INTO uta_accounts VALUES (?,0)", (account_id,))
                self._event(connection, "ACCOUNT_CREATED", account_id, {"account_id": account_id})
            return self._account(connection, account_id)

    def _validate_market_command(self, snapshot: MarketSnapshot) -> str:
        if not isinstance(snapshot, MarketSnapshot):
            raise ServiceError("invalid_input", "market must be a MarketSnapshot")
        try:
            snapshot.validate(now=self._now(), max_age=self.max_price_age)
        except RiskInputError as exc:
            raise ServiceError("invalid_market", str(exc)) from exc
        usd = snapshot.assets.get("USD")
        if usd is None or usd.price != 1 or usd.collateral_factor != 1:
            raise ServiceError("invalid_market", "USD settlement requires price and collateral_factor equal to one")
        if any(spec.maintenance_margin_rate <= 0 or spec.initial_margin_rate <= 0
               for spec in snapshot.instruments.values()):
            raise ServiceError("invalid_market", "trading instruments require strictly positive maintenance and initial margin rates")
        self._validate_policy_market(snapshot)
        return snapshot.to_json()

    def publish_market(self, snapshot: MarketSnapshot) -> dict:
        payload = self._validate_market_command(snapshot)
        with self._transaction() as connection:
            return self._publish_market(connection, snapshot, payload=payload)

    def _publish_market(self, connection, snapshot: MarketSnapshot, *, payload: str | None = None) -> dict:
        """Publish while joining the caller's financial/receipt transaction."""
        if payload is None:
            payload = self._validate_market_command(snapshot)
        # A queued publisher may have waited for another writer; freshness
        # is a commit-time admission condition, not just a parse-time one.
        try:
            snapshot.validate(now=self._now(), max_age=self.max_price_age)
        except RiskInputError as exc:
            raise ServiceError("invalid_market", str(exc)) from exc
        market_id = None
        if self.audit is not None:
            market_id = self.audit.archive_market(connection, payload, origin="PUBLISHED", recorded_at=self._now().isoformat())
        previous_row = connection.execute("SELECT payload FROM uta_market WHERE singleton=1").fetchone()
        if previous_row is not None:
            previous = MarketSnapshot.from_json(previous_row["payload"])
            if snapshot.version < previous.version or snapshot.observed_at < previous.observed_at:
                raise ServiceError("market_regression", "market version or timestamp regressed", 409)
            if snapshot.version == previous.version:
                if payload != previous_row["payload"]:
                    raise ServiceError("market_conflict", "market version reused with different content", 409)
                result = {"version": snapshot.version, "observed_at": snapshot.observed_at.isoformat()}
                if market_id is not None:
                    result["market_snapshot_id"] = market_id
                return result
        for row in connection.execute("SELECT DISTINCT symbol FROM uta_positions UNION SELECT DISTINCT symbol FROM uta_orders WHERE status IN ('OPEN','PARTIALLY_FILLED')"):
            if row["symbol"] not in snapshot.instruments:
                raise ServiceError("market_incomplete", "cannot remove a live instrument specification", 409)
        # Positive funded assets need pricing even when no positions exist.
        for account in connection.execute("SELECT account_id FROM uta_accounts"):
            for asset in self.scales:
                if (asset not in snapshot.assets and
                        self.ledger.balance(self._customer(account["account_id"]), asset, connection=connection)):
                    raise ServiceError("market_incomplete", "cannot remove funded collateral specification", 409)
        for debt in connection.execute("SELECT asset,principal,interest FROM uta_liabilities"):
            if (debt["asset"] not in snapshot.assets and
                    Fraction(Decimal(debt["principal"])) + Fraction(Decimal(debt["interest"]))):
                raise ServiceError("market_incomplete", "cannot remove gross liability asset specification", 409)
        connection.execute("INSERT INTO uta_market VALUES (1,?) ON CONFLICT(singleton) DO UPDATE SET payload=excluded.payload", (payload,))
        result = {"version": snapshot.version, "observed_at": snapshot.observed_at.isoformat()}
        if market_id is not None:
            result["market_snapshot_id"] = market_id
        self._event(connection, "MARKET_PUBLISHED", None, result)
        return result

    def deposit(self, account_id: str, event_id: str, asset: str, amount: Decimal) -> dict:
        for value, field in ((account_id, "account_id"), (event_id, "event_id"), (asset, "asset")):
            _name(value, field)
        _amount(amount, "amount", positive=True)
        if asset not in self.scales:
            raise ServiceError("unknown_asset", "asset is not configured")
        amount_text = _text(amount)
        with self._transaction() as connection:
            self._require_account(connection, account_id)
            previous = connection.execute("SELECT * FROM uta_deposits WHERE account_id=? AND event_id=?", (account_id, event_id)).fetchone()
            if previous:
                if previous["asset"] != asset or previous["amount"] != amount_text:
                    raise ServiceError("idempotency_conflict", "deposit ID was reused with different content", 409)
                return self._account(connection, account_id)
            self.ledger.post(_key("deposit", account_id, event_id),
                             [Posting(self._customer(account_id), asset, amount),
                              Posting("system:custody", asset, _exact(-Fraction(amount)))], connection=connection)
            connection.execute("INSERT INTO uta_deposits VALUES (?,?,?,?)", (account_id, event_id, asset, amount_text))
            version = self._bump(connection, account_id)
            self._event(connection, "DEPOSIT_POSTED", account_id,
                        {"event_id": event_id, "asset": asset, "amount": amount_text, "version": version})
            return self._account(connection, account_id)

    def account(self, account_id: str) -> dict:
        _name(account_id, "account_id")
        with self._transaction() as connection:
            return self._account(connection, account_id)

    def accounts(self) -> list[dict]:
        """Return one transactionally consistent local supervisor account list."""
        with self._transaction() as connection:
            return [self._account(connection, row["account_id"])
                    for row in connection.execute("SELECT account_id FROM uta_accounts ORDER BY account_id").fetchall()]

    def risk(self, account_id: str) -> dict:
        _name(account_id, "account_id")
        with self._transaction() as connection:
            self._require_account(connection, account_id)
            return self._risk(connection, account_id, self._market(connection))

    def submit_order(self, account_id: str, order_id: str, symbol: str,
                     quantity: Decimal, limit_price: Decimal, *, reduce_only: bool = False) -> dict:
        self._validate_order_command(account_id, order_id, symbol, quantity, limit_price,
                                     reduce_only=reduce_only)
        with self._transaction() as connection:
            return self._admit_order(connection, account_id, order_id, symbol, quantity, limit_price,
                                     reduce_only=reduce_only)

    @staticmethod
    def _validate_order_command(account_id: str, order_id: str, symbol: str,
                                quantity: Decimal, limit_price: Decimal, *, reduce_only: bool = False) -> None:
        """Shared input boundary for synchronous and grouped admission."""
        for value, field in ((account_id, "account_id"), (order_id, "order_id"), (symbol, "symbol")):
            _name(value, field)
        _amount(quantity, "quantity", nonzero=True)
        _amount(limit_price, "limit_price", positive=True)
        if type(reduce_only) is not bool:
            raise ServiceError("invalid_input", "reduce_only must be a boolean")
        if order_id.startswith("liq:"):
            raise ServiceError("invalid_input", "liq: order IDs are reserved for the risk supervisor")

    def _admit_order(self, connection, account_id: str, order_id: str, symbol: str,
                     quantity: Decimal, limit_price: Decimal, *, reduce_only: bool = False) -> dict:
        """Admit validated inputs while joining an already-held write transaction."""
        quantity_text, price_text = _text(quantity), _text(limit_price)
        self._require_account(connection, account_id)
        previous = connection.execute("SELECT * FROM uta_orders WHERE account_id=? AND order_id=?", (account_id, order_id)).fetchone()
        if previous:
            if (previous["symbol"], previous["quantity"], previous["limit_price"], bool(previous["reduce_only"])) != (symbol, quantity_text, price_text, reduce_only):
                raise ServiceError("idempotency_conflict", "order ID was reused with different content", 409)
            return self._order(previous, self._market(connection, fresh=False))
        market = self._market(connection)
        self._halted(connection)  # Corrupt control state blocks reductions too.
        self._check_product(symbol, quantity, limit_price, reduce_only=reduce_only)
        if symbol not in market.instruments:
            raise ServiceError("unknown_instrument", "instrument is not in the trusted market snapshot")
        if not reduce_only:
            self._require_exposure_allowed(connection, account_id)
        live = self._live_orders(connection, account_id)
        if len(live) >= 1000:
            raise ServiceError("order_limit", "account has too many outstanding orders", 409)
        proposed = {"symbol": symbol, "quantity": quantity_text, "filled_quantity": "0",
                    "limit_price": price_text, "reduce_only": reduce_only}
        reserve = self._reserve(proposed, market)
        current = self._risk(connection, account_id, market)
        positions = self._positions(connection, account_id)
        old_quantity = positions.get(symbol, (_ZERO, _ZERO))[0]
        if reduce_only:
            held = sum((abs(Fraction(Decimal(order["quantity"])) - Fraction(Decimal(order["filled_quantity"])))
                        for order in live if order["symbol"] == symbol and order["reduce_only"]), Fraction(0))
            if not old_quantity or (quantity > 0) == (old_quantity > 0) or held + abs(Fraction(quantity)) > abs(Fraction(old_quantity)):
                raise ServiceError("reduce_only_violation", "reduce-only quantity exceeds unreserved position", 409)
            next_positions, pnl = self._project_fill(positions, symbol, quantity, limit_price)
            fee = self._fee(quantity, limit_price)
            projected = self._risk(connection, account_id, market, positions=next_positions,
                                   balance_delta=_exact(Fraction(pnl) - Fraction(fee)))
            self._check_reduction_surplus(current, projected)
        elif Fraction(Decimal(current["available_margin"])) < Fraction(reserve):
            raise ServiceError("insufficient_margin", "insufficient available margin for order and fee reserve", 409)
        else:
            # Initial-margin availability may equal zero, but a new exposure
            # must retain strictly positive maintenance surplus. Revalue the
            # whole projected account after settlement rounding and fees.
            next_positions, pnl = self._project_fill(positions, symbol, quantity, limit_price)
            fee = self._fee(quantity, limit_price)
            projected = self._risk(connection, account_id, market, positions=next_positions,
                                   balance_delta=_exact(Fraction(pnl) - Fraction(fee)))
            self._require_maintenance_surplus(projected)
        audit_before = self._audit_state(connection, account_id) if self.audit is not None else None
        market_id = self.audit.market_ref(connection, market) if self.audit is not None else None
        decision_id = self.audit.decision_id("ORDER_ACCEPTED", account_id, order_id) if self.audit is not None else None
        version = self._bump(connection, account_id)
        columns = ",admission_decision_id" if decision_id is not None else ""
        placeholder = ",?" if decision_id is not None else ""
        arguments = (account_id, order_id, symbol, quantity_text, price_text, int(reduce_only), "0", version, self._now().isoformat())
        connection.execute(f"INSERT INTO uta_orders(account_id,order_id,symbol,quantity,limit_price,reduce_only,filled_quantity,status,version,created_at{columns}) VALUES (?,?,?,?,?,?,?,'OPEN',?,?{placeholder})",
                           arguments + ((decision_id,) if decision_id is not None else ()))
        result = self._order(connection.execute("SELECT * FROM uta_orders WHERE account_id=? AND order_id=?", (account_id, order_id)).fetchone(), market)
        if self.audit is not None:
            self.audit.record(connection, decision_id=decision_id, kind="ORDER_ACCEPTED", account_id=account_id,
                business_id=order_id, market_id=market_id, before=audit_before, after=self._audit_state(connection, account_id),
                operation={"order_id": order_id, "symbol": symbol, "quantity": quantity_text,
                           "limit_price": price_text, "reduce_only": reduce_only},
                summary={"reserved_margin": _text(reserve), "risk_before": current,
                         "risk_after": self._risk(connection, account_id, market),
                         "projected_execution": projected,
                         "admission": {"format": 1, "contract": ADMISSION_CONTRACT,
                                       "projected_realized_pnl": _text(pnl),
                                       "projected_fee": _text(fee)}}, recorded_at=self._now().isoformat())
        self._event(connection, "ORDER_ACCEPTED", account_id, result)
        return result

    @staticmethod
    def _require_unfrozen(connection, account_id: str) -> None:
        state = connection.execute("SELECT state FROM uta_liquidation_accounts WHERE account_id=?", (account_id,)).fetchone()
        if state is not None and state["state"] != "NORMAL":
            raise ServiceError("account_frozen", "account is frozen by the risk supervisor", 409)

    def _require_exposure_allowed(self, connection, account_id: str) -> None:
        """Shared halt/freeze policy for order, matching and credit writers."""
        if self._halted(connection):
            raise ServiceError("trading_halted", "new exposure is halted", 409)
        self._require_unfrozen(connection, account_id)

    @staticmethod
    def _check_reduction_surplus(current: dict, projected: dict) -> None:
        before = Fraction(Decimal(current["equity"])) - Fraction(Decimal(current["maintenance_margin"]))
        after = Fraction(Decimal(projected["equity"])) - Fraction(Decimal(projected["maintenance_margin"]))
        if after < before:
            raise ServiceError("unsafe_reduction", "reduce-only execution would worsen maintenance margin surplus", 409)

    @staticmethod
    def _require_maintenance_surplus(projected: dict) -> None:
        if Fraction(Decimal(projected["equity"])) <= Fraction(Decimal(projected["maintenance_margin"])):
            raise ServiceError("insufficient_margin", "new exposure requires positive maintenance margin surplus", 409)

    def cancel_order(self, account_id: str, order_id: str) -> dict:
        self._validate_cancel_command(account_id, order_id)
        with self._transaction() as connection:
            return self._cancel_order(connection, account_id, order_id)

    @staticmethod
    def _validate_cancel_command(account_id: str, order_id: str) -> None:
        _name(account_id, "account_id")
        _name(order_id, "order_id")
        if order_id.startswith("liq:"):
            raise ServiceError("liquidation_order_protected", "only the risk supervisor may cancel a liquidation order", 409)

    def _cancel_order(self, connection, account_id: str, order_id: str) -> dict:
        """Cancel validated caller input while joining an existing transaction."""
        self._require_account(connection, account_id)
        row = connection.execute("SELECT * FROM uta_orders WHERE account_id=? AND order_id=?", (account_id, order_id)).fetchone()
        if row is None:
            raise ServiceError("order_not_found", "unknown order", 404)
        if row["status"] in _LIVE:
            version = self._bump(connection, account_id)
            connection.execute("UPDATE uta_orders SET status='CANCELLED',version=? WHERE account_id=? AND order_id=?", (version, account_id, order_id))
            row = connection.execute("SELECT * FROM uta_orders WHERE account_id=? AND order_id=?", (account_id, order_id)).fetchone()
            self._event(connection, "ORDER_CANCELLED", account_id, self._order(row))
        return self._order(row)

    def _project_fill(self, positions: dict, symbol: str, quantity: Decimal, price: Decimal) -> tuple[dict, Decimal]:
        result = dict(positions)
        old_quantity, old_cost = result.get(symbol, (_ZERO, _ZERO))
        old, fill, execution = Fraction(old_quantity), Fraction(quantity), Fraction(price)
        next_quantity, pnl = old + fill, Fraction(0)
        if abs(next_quantity) > Fraction(_MAX_INPUT):
            raise ServiceError("position_limit", "position magnitude exceeds supported limit", 409)
        if not old or (old > 0) == (fill > 0):
            cost = Fraction(old_cost) + fill * execution
        else:
            sign = 1 if old > 0 else -1
            closed = min(abs(old), abs(fill))
            # A tiny surviving basis can cross zero when settlement dust is
            # carried forward; its sign must be preserved on the next close.
            exact_pnl = sign * closed * execution - Fraction(old_cost) * closed / abs(old)
            pnl = Fraction(self._rounded(exact_pnl))
            if abs(fill) < abs(old):
                # Keep settlement rounding dust in the surviving cost basis.
                cost = Fraction(old_cost) - sign * closed * execution + pnl
            elif next_quantity:
                cost = next_quantity * execution
            else:
                cost = Fraction(0)
        if next_quantity:
            result[symbol] = (_exact(next_quantity), _exact(cost))
        else:
            result.pop(symbol, None)
        return result, _exact(pnl)

    def apply_fill(self, account_id: str, order_id: str, fill_id: str,
                   quantity: Decimal, price: Decimal) -> dict:
        """Authorize and settle a local execution atomically.

        This is not an ingestion endpoint for an execution already made at an
        external venue: local terminal-order and reduce-only checks can reject
        the command. External execution must never precede this authorization.
        """
        with self._transaction() as connection:
            return self._apply_fill(connection, account_id, order_id, fill_id, quantity, price)

    def _apply_fill(self, connection, account_id: str, order_id: str, fill_id: str,
                    quantity: Decimal, price: Decimal) -> dict:
        """Join the caller's transaction; paired matching must use this helper."""
        for value, field in ((account_id, "account_id"), (order_id, "order_id"), (fill_id, "fill_id")):
            _name(value, field)
        _amount(quantity, "quantity", nonzero=True)
        _amount(price, "price", positive=True)
        qtext, ptext = _text(quantity), _text(price)
        self._require_account(connection, account_id)
        row = connection.execute("SELECT * FROM uta_orders WHERE account_id=? AND order_id=?", (account_id, order_id)).fetchone()
        if row is None:
            raise ServiceError("order_not_found", "unknown order", 404)
        previous = connection.execute("SELECT * FROM uta_fills WHERE account_id=? AND fill_id=?", (account_id, fill_id)).fetchone()
        if previous:
            if (previous["order_id"], previous["quantity"], previous["price"]) != (order_id, qtext, ptext):
                raise ServiceError("idempotency_conflict", "fill ID was reused with different content", 409)
            replayed = self._order(row, self._market(connection, fresh=False))
            if "execution_decision_id" in previous.keys():
                replayed["execution_decision_id"] = previous["execution_decision_id"]
                replayed["execution_evidence"] = "recorded" if previous["execution_decision_id"] else "legacy_missing"
            return replayed
        if row["status"] not in _LIVE:
            raise ServiceError("order_closed", "cannot fill a terminal order", 409)
        remaining = Fraction(Decimal(row["quantity"])) - Fraction(Decimal(row["filled_quantity"]))
        if (quantity > 0) != (remaining > 0) or abs(Fraction(quantity)) > abs(remaining):
            raise ServiceError("invalid_fill", "fill quantity has wrong sign or exceeds remaining order", 409)
        limit = Decimal(row["limit_price"])
        if quantity > 0 and price > limit or quantity < 0 and price < limit:
            raise ServiceError("invalid_fill", "fill price violates order limit", 409)
        positions = self._positions(connection, account_id)
        next_positions, pnl = self._project_fill(positions, row["symbol"], quantity, price)
        fee = self._fill_fee(connection, account_id, order_id, quantity, price)
        market = self._market(connection)
        self._halted(connection)
        self._check_product(row["symbol"], quantity, price, reduce_only=bool(row["reduce_only"]), partial_fill=True)
        if not row["reduce_only"]:
            self._require_exposure_allowed(connection, account_id)
        filled = _exact(Fraction(Decimal(row["filled_quantity"])) + Fraction(quantity))
        status = "FILLED" if filled == Decimal(row["quantity"]) else "PARTIALLY_FILLED"
        next_notional = _exact(Fraction(Decimal(row["fee_notional"])) + abs(Fraction(quantity)) * Fraction(price))
        next_charged_fee = _exact(Fraction(Decimal(row["charged_fee"])) + Fraction(fee))
        if row["reduce_only"]:
            old_quantity = positions.get(row["symbol"], (_ZERO, _ZERO))[0]
            if not old_quantity or (quantity > 0) == (old_quantity > 0) or abs(Fraction(quantity)) > abs(Fraction(old_quantity)):
                raise ServiceError("reduce_only_violation", "fill would increase or reverse reduce-only position", 409)
            current = self._risk(connection, account_id, market)
            projected = self._risk(connection, account_id, market, positions=next_positions,
                                   balance_delta=_exact(Fraction(pnl) - Fraction(fee)))
            self._check_reduction_surplus(current, projected)
        else:
            projected = self._risk(connection, account_id, market, positions=next_positions,
                                   balance_delta=_exact(Fraction(pnl) - Fraction(fee)), reserve_exclude=order_id)
            remainder = dict(row)
            remainder.update(filled_quantity=_text(filled), fee_notional=_text(next_notional),
                             charged_fee=_text(next_charged_fee))
            remaining_reserve = Fraction(self._reserve(remainder, market)) if status != "FILLED" else Fraction(0)
            if Fraction(Decimal(projected["available_margin"])) - remaining_reserve < 0:
                raise ServiceError("insufficient_margin", "latest market no longer supports this local execution", 409)
            self._require_maintenance_surplus(projected)
        audit_before = self._audit_state(connection, account_id) if self.audit is not None else None
        audit_risk_before = self._risk(connection, account_id, market) if self.audit is not None else None
        market_id = self.audit.market_ref(connection, market) if self.audit is not None else None
        decision_id = self.audit.decision_id("FILL_CONFIRMED", account_id, fill_id) if self.audit is not None else None
        postings = []
        if pnl:
            postings.extend((Posting(self._customer(account_id), "USD", pnl),
                             Posting("system:realized-pnl", "USD", _exact(-Fraction(pnl)))))
        if fee:
            postings.extend((Posting(self._customer(account_id), "USD", _exact(-Fraction(fee))),
                             Posting("system:fees", "USD", fee)))
        if postings:
            self.ledger.post(_key("fill", account_id, fill_id), postings, connection=connection)
        connection.execute("DELETE FROM uta_positions WHERE account_id=? AND symbol=?", (account_id, row["symbol"]))
        if row["symbol"] in next_positions:
            q, cost = next_positions[row["symbol"]]
            connection.execute("INSERT INTO uta_positions VALUES (?,?,?,?)", (account_id, row["symbol"], _text(q), _text(cost)))
        version = self._bump(connection, account_id)
        connection.execute("UPDATE uta_orders SET filled_quantity=?,status=?,version=?,fee_notional=?,charged_fee=? WHERE account_id=? AND order_id=?",
                           (_text(filled), status, version, _text(next_notional), _text(next_charged_fee), account_id, order_id))
        columns = ",execution_decision_id" if decision_id is not None else ""
        placeholder = ",?" if decision_id is not None else ""
        arguments = (account_id, fill_id, order_id, qtext, ptext, _text(pnl), _text(fee))
        connection.execute(f"INSERT INTO uta_fills(account_id,fill_id,order_id,quantity,price,realized_pnl,fee{columns}) VALUES (?,?,?,?,?,?,?{placeholder})",
                           arguments + ((decision_id,) if decision_id is not None else ()))
        updated = connection.execute("SELECT * FROM uta_orders WHERE account_id=? AND order_id=?", (account_id, order_id)).fetchone()
        result = self._order(updated, market)
        if decision_id is not None:
            result["execution_decision_id"] = decision_id
            result["execution_evidence"] = "recorded"
        self._event(connection, "FILL_APPLIED", account_id,
                    {"fill_id": fill_id, "quantity": qtext, "price": ptext,
                     "realized_pnl": _text(pnl), "fee": _text(fee), "order": result,
                     **({"decision_id": decision_id} if decision_id is not None else {})})
        self._invalidate_reductions(connection, account_id, next_positions)
        if self.audit is not None:
            self.audit.record(connection, decision_id=decision_id, kind="FILL_CONFIRMED", account_id=account_id,
                business_id=fill_id, market_id=market_id, before=audit_before, after=self._audit_state(connection, account_id),
                operation={"order_id": order_id, "fill_id": fill_id, "symbol": row["symbol"], "quantity": qtext, "price": ptext},
                summary={"realized_pnl": _text(pnl), "fee": _text(fee), "risk_before": audit_risk_before,
                         "risk_after": self._risk(connection, account_id, market)}, recorded_at=self._now().isoformat())
        return result

    def _invalidate_reductions(self, connection, account_id: str, positions: dict) -> None:
        used: dict[str, Fraction] = {}
        for row in self._live_orders(connection, account_id):
            if not row["reduce_only"]:
                continue
            symbol = row["symbol"]
            quantity = Fraction(Decimal(row["quantity"])) - Fraction(Decimal(row["filled_quantity"]))
            position = Fraction(positions.get(symbol, (_ZERO, _ZERO))[0])
            held = used.get(symbol, Fraction(0)) + abs(quantity)
            if not position or (position > 0) == (quantity > 0) or held > abs(position):
                version = self._bump(connection, account_id)
                connection.execute("UPDATE uta_orders SET status='CANCELLED',version=? WHERE account_id=? AND order_id=?", (version, account_id, row["order_id"]))
                event = self._order(connection.execute("SELECT * FROM uta_orders WHERE account_id=? AND order_id=?", (account_id, row["order_id"])).fetchone())
                event["reason"] = "position_changed"
                self._event(connection, "ORDER_CANCELLED", account_id, event)
            else:
                used[symbol] = held

    def orders(self, account_id: str) -> list[dict]:
        _name(account_id, "account_id")
        with self._transaction() as connection:
            self._require_account(connection, account_id)
            rows = connection.execute("SELECT * FROM uta_orders WHERE account_id=? ORDER BY rowid", (account_id,)).fetchall()
            market = self._market(connection, fresh=False) if rows else None
            return [self._order(row, market) for row in rows]

    def order(self, account_id: str, order_id: str) -> dict:
        """Reconcile one original client order ID, including after a timeout."""
        _name(account_id, "account_id")
        _name(order_id, "order_id")
        with self._transaction() as connection:
            self._require_account(connection, account_id)
            row = connection.execute("SELECT * FROM uta_orders WHERE account_id=? AND order_id=?",
                                     (account_id, order_id)).fetchone()
            if row is None:
                raise ServiceError("order_not_found", "unknown order", 404)
            return self._order(row, self._market(connection, fresh=False))

    def _cancel_locked(self, connection, row, reason: str) -> dict:
        version = self._bump(connection, row["account_id"])
        connection.execute("UPDATE uta_orders SET status='CANCELLED',version=? WHERE account_id=? AND order_id=?",
                           (version, row["account_id"], row["order_id"]))
        result = self._order(connection.execute("SELECT * FROM uta_orders WHERE account_id=? AND order_id=?",
                                               (row["account_id"], row["order_id"])).fetchone())
        payload = dict(result, reason=reason)
        self._event(connection, "ORDER_CANCELLED", row["account_id"], payload)
        return result

    def _liquidation_state(self, connection, account_id: str, state: str,
                           cycle: int, revision: int, market_version: int | None,
                           position_digest: str | None, previous: str,
                           *, reason: str | None = None) -> None:
        connection.execute("""INSERT INTO uta_liquidation_accounts VALUES (?,?,?,?,?,?)
                              ON CONFLICT(account_id) DO UPDATE SET state=excluded.state,
                              cycle=excluded.cycle,revision=excluded.revision,
                              plan_market_version=excluded.plan_market_version,
                              plan_position_digest=excluded.plan_position_digest""",
                           (account_id, state, cycle, revision, market_version, position_digest))
        if state != previous:
            version = self._bump(connection, account_id)
            self._event(connection, "LIQUIDATION_STATE_CHANGED", account_id,
                        {"state": state, "previous_state": previous, "cycle": cycle,
                         "version": version, "reason": reason})

    def supervise_account(self, account_id: str, *, connection=None) -> dict:
        """Atomically freeze distress, cancel locally and queue strict reductions.

        This method never fabricates an execution. A separate local matcher must
        find a counterparty and authorize settlement. A stale cycle preserves
        the pending plan and reports BLOCKED without cancelling its orders.
        A supplied connection joins an active transaction of this database;
        its caller owns COMMIT and must not publish a result before it succeeds.
        """
        _name(account_id, "account_id")
        with self._transaction() if connection is None else self.database._using(connection) as connection:
            self._require_account(connection, account_id)
            previous = connection.execute("SELECT * FROM uta_liquidation_accounts WHERE account_id=?", (account_id,)).fetchone()
            previous_state = previous["state"] if previous else "NORMAL"
            cycle, revision = (previous["cycle"], previous["revision"]) if previous else (0, 0)
            try:
                market = self._market(connection)
            except ServiceError as exc:
                return {"account_id": account_id, "state": "BLOCKED", "persisted_state": previous_state,
                        "cycle": cycle, "revision": revision, "replanned": False,
                        "created_orders": [], "cancelled_orders": [], "reason": exc.code}
            positions = self._positions(connection, account_id)
            digest = sha256(_json([[symbol, _text(q), _text(cost)]
                                   for symbol, (q, cost) in sorted(positions.items())]).encode()).hexdigest()
            risk = self._risk(connection, account_id, market)
            equity, mm = Fraction(Decimal(risk["equity"])), Fraction(Decimal(risk["maintenance_margin"]))
            cancelled_spot = []
            if equity <= mm or Decimal(risk["available_margin"]) < 0 or previous_state != "NORMAL":
                has_spot = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='uta_spot_orders'").fetchone()
                if has_spot is not None:
                    # Locks remove collateral from risk, but releasing a pending
                    # order is not an economic loss. Revalue after release before
                    # deciding whether any position actually needs liquidation.
                    from .spot import cancel_all_spot_orders
                    cancelled_spot = cancel_all_spot_orders(self, connection, account_id, "risk_supervisor")
                    risk = self._risk(connection, account_id, market)
                    equity, mm = Fraction(Decimal(risk["equity"])), Fraction(Decimal(risk["maintenance_margin"]))
            has_debt = any(Fraction(Decimal(row["principal"])) + Fraction(Decimal(row["interest"])) > 0
                           for row in connection.execute("SELECT principal,interest FROM uta_liabilities WHERE account_id=?", (account_id,)))
            loan_blocked = False
            if not positions:
                if equity < 0:
                    state = "BANKRUPT"
                elif has_debt and (equity <= mm or previous_state != "NORMAL" and equity <= mm * Fraction(11, 10)):
                    # Loan-only distress has no perpetual position to reduce.
                    # Freeze until a real repayment/conversion adapter or a cash
                    # injection resolves it; never invent a forced spot fill.
                    state, loan_blocked = "BLOCKED", True
                else:
                    state = "NORMAL"
            elif previous_state != "NORMAL":
                state = "NORMAL" if equity > mm * Fraction(11, 10) else "LIQUIDATING"
            else:
                state = "LIQUIDATING" if equity <= mm else "NORMAL"
            result = {"account_id": account_id, "state": state, "cycle": cycle, "revision": revision,
                      "market_version": market.version, "source_account_version": risk["account_version"],
                      "created_orders": [], "cancelled_orders": [], "cancelled_spot_orders": cancelled_spot,
                      "equity": risk["equity"], "maintenance_margin": risk["maintenance_margin"],
                      "replanned": False, **self._policy_versions()}
            if state == "NORMAL":
                for order in self._live_orders(connection, account_id):
                    if order["order_id"].startswith("liq:"):
                        result["cancelled_orders"].append(self._cancel_locked(connection, order, "risk_recovered"))
                self._liquidation_state(connection, account_id, state, cycle, revision,
                                        None, None, previous_state)
            elif state == "BANKRUPT":
                for order in self._live_orders(connection, account_id):
                    result["cancelled_orders"].append(self._cancel_locked(connection, order, "account_bankrupt"))
                self._liquidation_state(connection, account_id, state, cycle, revision,
                                        market.version, digest, previous_state)
            elif loan_blocked:
                if previous_state == "NORMAL":
                    cycle += 1
                if previous_state != "BLOCKED":
                    revision += 1
                reason = "loan_liquidation_adapter_required"
                for order in self._live_orders(connection, account_id):
                    result["cancelled_orders"].append(self._cancel_locked(connection, order, reason))
                self._liquidation_state(connection, account_id, state, cycle, revision,
                                        market.version, digest, previous_state, reason=reason)
                result.update(cycle=cycle, revision=revision, reason=reason)
            elif (previous is not None and previous_state in ("LIQUIDATING", "BLOCKED")
                  and previous["plan_market_version"] == market.version
                  and previous["plan_position_digest"] == digest
                  and (previous_state == "BLOCKED" or self._liquidation_plan_intact(connection, account_id, positions, market))):
                result["state"] = previous_state
            else:
                if previous_state == "NORMAL":
                    cycle += 1
                revision += 1
                result.update(cycle=cycle, revision=revision, replanned=True)
                for order in self._live_orders(connection, account_id):
                    result["cancelled_orders"].append(self._cancel_locked(connection, order, "liquidation_replan"))
                plan, blocked = [], None
                try:
                    if len(positions) > 1000:
                        raise ServiceError("order_limit", "too many positions for a bounded liquidation plan", 409)
                    for symbol, (position, _) in sorted(positions.items()):
                        quantity = _exact(-Fraction(position))
                        price = market.instruments[symbol].mark_price
                        _amount(quantity, "liquidation quantity", nonzero=True)
                        _amount(price, "liquidation price", positive=True)
                        self._check_product(symbol, quantity, price, reduce_only=True)
                        projected_positions, pnl = self._project_fill(positions, symbol, quantity, price)
                        fee = self._fee(quantity, price)
                        projected = self._risk(connection, account_id, market, positions=projected_positions,
                                               balance_delta=_exact(Fraction(pnl) - Fraction(fee)))
                        self._check_reduction_surplus(risk, projected)
                        identifier = f"liq:{cycle}:{revision}:" + sha256(symbol.encode()).hexdigest()[:24]
                        plan.append((identifier, symbol, quantity, price))
                except ServiceError as exc:
                    blocked = exc.code
                state = "BLOCKED" if blocked else "LIQUIDATING"
                self._liquidation_state(connection, account_id, state, cycle, revision,
                                        market.version, digest, previous_state, reason=blocked)
                if blocked is None:
                    for identifier, symbol, quantity, price in plan:
                        result["created_orders"].append(self._admit_order(connection, account_id, identifier,
                                                                        symbol, quantity, price, reduce_only=True))
                result.update(state=state, reason=blocked)
                self._event(connection, "LIQUIDATION_REPLANNED", account_id,
                            {"state": state, "cycle": cycle, "revision": revision,
                             "market_version": market.version, "position_digest": digest,
                             "created_order_ids": [order["order_id"] for order in result["created_orders"]],
                             "cancelled_order_ids": [order["order_id"] for order in result["cancelled_orders"]],
                             "reason": blocked})
            result["account_version"] = self._require_account(connection, account_id)["version"]
            return result

    def _liquidation_plan_intact(self, connection, account_id: str, positions: dict,
                                  market: MarketSnapshot) -> bool:
        live = [order for order in self._live_orders(connection, account_id) if order["order_id"].startswith("liq:")]
        if len(live) != len(positions):
            return False
        seen = set()
        for order in live:
            symbol = order["symbol"]
            if symbol in seen or symbol not in positions or not order["reduce_only"]:
                return False
            seen.add(symbol)
            remaining = Fraction(Decimal(order["quantity"])) - Fraction(Decimal(order["filled_quantity"]))
            if remaining != -Fraction(positions[symbol][0]) or Decimal(order["limit_price"]) != market.instruments[symbol].mark_price:
                return False
        return True

    def account_events(self, account_id: str, after: int = 0, limit: int = 100) -> list[dict]:
        """Use the global cursor with an account predicate before applying limit."""
        return self.events(after=after, limit=limit, account_id=account_id)

    def events(self, after: int = 0, limit: int = 100, *, account_id: str | None = None) -> list[dict]:
        if type(after) is not int or after < 0 or after > 2 ** 63 - 1 or type(limit) is not int or not 1 <= limit <= 1000:
            raise ServiceError("invalid_input", "event cursor must be nonnegative and limit must be 1..1000")
        with self._transaction() as connection:
            if account_id is not None:
                _name(account_id, "account_id")
                self._require_account(connection, account_id)
                rows = connection.execute("SELECT * FROM uta_events WHERE sequence>? AND account_id=? ORDER BY sequence LIMIT ?", (after, account_id, limit))
            else:
                rows = connection.execute("SELECT * FROM uta_events WHERE sequence>? ORDER BY sequence LIMIT ?", (after, limit))
            return [{"sequence": row["sequence"], "event_type": row["event_type"],
                     "account_id": row["account_id"], "payload": json.loads(row["payload"]),
                     "created_at": row["created_at"]} for row in rows]

    def set_kill_switch(self, enabled: bool) -> dict:
        if type(enabled) is not bool:
            raise ServiceError("invalid_input", "enabled must be a boolean")
        with self._transaction() as connection:
            return self._set_kill_switch(connection, enabled)

    def _set_kill_switch(self, connection, enabled: bool) -> dict:
        """Change the local halt and its event in the existing transaction."""
        if type(enabled) is not bool:
            raise ServiceError("invalid_input", "enabled must be a boolean")
        value = "true" if enabled else "false"
        previous = connection.execute("SELECT value FROM uta_config WHERE key='halted'").fetchone()
        old = previous["value"] if previous is not None else None
        if old != value:
            connection.execute("INSERT INTO uta_config VALUES ('halted',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (value,))
            self._event(connection, "KILL_SWITCH_CHANGED", None, {"enabled": enabled})
        return {"enabled": enabled}

    def readiness(self) -> dict:
        try:
            with self._transaction() as connection:
                from .writer_fence import _load
                state = _load(connection)
                if state is not None and state.get("credit_format") == 2:
                    return {"ready": False, "reason": "internal_credit_authority_not_trading",
                            **self._policy_versions()}
                halted = self._halted(connection)
                market = self._market(connection)
                return {"ready": not halted, "halted": halted, "market_version": market.version,
                        "reason": "trading_halted" if halted else "ready", **self._policy_versions()}
        except (ServiceError, sqlite3.DatabaseError, LedgerError):
            return {"ready": False, "reason": "storage_or_market_unavailable"}


# Capture the definition here, before any importing caller can extend the class.
# Matching must not learn its native baseline from the class's later live state.
# Keep raw descriptors (including properties), so checking never calls a getter.
_MATCHING_NATIVE_EXCHANGE_DEFINITION = (ExchangeService, tuple(vars(ExchangeService).items()))
