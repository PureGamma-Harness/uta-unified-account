"""Frozen scan settlement oracle copied from public base 03741af89c7848e18d29f0b4848f2098d00a7d97.

Only match_once is copied; shared service, ledger and reconciliation stay real.
This test fixture intentionally preserves the former repeated full-book scan.
"""
from decimal import Decimal
from fractions import Fraction
from uuid import uuid4

from uta.matching import Matcher, _TRANSIENT, _CANCEL_REJECTIONS
from uta.service import ServiceError, _exact, _name, _text


class ScanMatcher(Matcher):
    def match_once(self, symbol: str, max_matches: int = 100) -> dict:
        """Settle up to ``max_matches`` unique two-sided trades.

        A transient halt or stale market preserves queued orders. A per-account
        execution rejection rolls back both legs and cancels only the rejected
        order with an audit reason. Self-trade prevention cancels the newer order.
        Unexpected storage/logic failures abort the whole batch; no false success
        receipt is returned. Orders are not externally sent before this commit.
        """
        _name(symbol, "symbol")
        if type(max_matches) is not int or not 1 <= max_matches <= 1000:
            raise ServiceError("invalid_input", "max_matches must be an integer in 1..1000")
        result = {"symbol": symbol, "trades": [], "confirmed_trades": 0,
                  "cancelled_orders": [], "blocked": [], "market_version": None,
                  "attempts": 0, "batch_exhausted": False}
        with self.exchange._transaction() as connection:
            try:
                market = self.exchange._market(connection)
            except ServiceError as exc:
                if exc.code not in _TRANSIENT:
                    raise
                result["blocked"].append({"code": exc.code})
                return result
            if symbol not in market.instruments:
                raise ServiceError("unknown_instrument", "instrument is not in the trusted market snapshot")
            result["market_version"] = market.version
            # An adversarial book full of invalid/self-crossing orders must not
            # hold the global write authority indefinitely.
            budget = max_matches * 2 + 1
            while result["confirmed_trades"] < max_matches and result["attempts"] < budget:
                rows = connection.execute("""SELECT rowid AS book_sequence,* FROM uta_orders
                    WHERE symbol=? AND status IN ('OPEN','PARTIALLY_FILLED')""", (symbol,)).fetchall()
                buys = sorted((row for row in rows if self._remaining(row) > 0),
                              key=lambda row: (-Fraction(Decimal(row["limit_price"])), row["book_sequence"]))
                sells = sorted((row for row in rows if self._remaining(row) < 0),
                               key=lambda row: (Fraction(Decimal(row["limit_price"])), row["book_sequence"]))
                if not buys or not sells:
                    break
                buy, sell = buys[0], sells[0]
                if Decimal(buy["limit_price"]) < Decimal(sell["limit_price"]):
                    break
                result["attempts"] += 1
                if buy["account_id"] == sell["account_id"]:
                    taker = buy if buy["book_sequence"] > sell["book_sequence"] else sell
                    cancelled = self.exchange._cancel_locked(connection, taker, "self_trade_prevention")
                    result["cancelled_orders"].append(dict(cancelled, reason="self_trade_prevention"))
                    continue
                quantity = _exact(min(self._remaining(buy), -self._remaining(sell)))
                maker = buy if buy["book_sequence"] < sell["book_sequence"] else sell
                price = Decimal(maker["limit_price"])
                identity = self._identity(symbol, buy, sell, quantity, price)
                trade_id, buy_fill_id, sell_fill_id = "match:" + identity, "match:" + identity + ":b", "match:" + identity + ":s"
                if connection.execute("SELECT 1 FROM uta_matches WHERE trade_id=?", (trade_id,)).fetchone():
                    raise ServiceError("matching_corruption", "committed trade still has an unconsumed order state", 503)
                savepoint = "matching_" + uuid4().hex
                connection.execute(f"SAVEPOINT {savepoint}")
                rejected = buy
                try:
                    buy_order = self.exchange._apply_fill(connection, buy["account_id"], buy["order_id"],
                                                           buy_fill_id, quantity, price)
                    rejected = sell
                    sell_order = self.exchange._apply_fill(connection, sell["account_id"], sell["order_id"],
                                                            sell_fill_id, quantity.copy_negate(), price)
                    connection.execute("""INSERT INTO uta_matches (
                        trade_id,symbol,buy_account_id,buy_order_id,buy_fill_id,
                        sell_account_id,sell_order_id,sell_fill_id,buy_filled_before,sell_filled_before,
                        quantity,price,market_version,buy_version,sell_version,created_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (trade_id, symbol, buy["account_id"], buy["order_id"], buy_fill_id,
                         sell["account_id"], sell["order_id"], sell_fill_id, buy["filled_quantity"],
                         sell["filled_quantity"], _text(quantity), _text(price), market.version,
                         buy_order["version"], sell_order["version"], self.exchange._now().isoformat()))
                    receipt = self._receipt(connection.execute("SELECT * FROM uta_matches WHERE trade_id=?", (trade_id,)).fetchone())
                    self.exchange._event(connection, "MATCH_CONFIRMED", None, receipt)
                    for side, order, fill_id in (("buy", buy_order, buy_fill_id), ("sell", sell_order, sell_fill_id)):
                        # Private events identify the customer's own order; the
                        # counterparty account identity stays in operator audit.
                        self.exchange._event(connection, "TRADE_CONFIRMED", order["account_id"],
                                             {"trade_id": trade_id, "symbol": symbol, "side": side,
                                              "order_id": order["order_id"], "fill_id": fill_id,
                                              "quantity": _text(quantity), "price": _text(price),
                                              "market_version": market.version})
                    connection.execute(f"RELEASE SAVEPOINT {savepoint}")
                except ServiceError as exc:
                    connection.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
                    connection.execute(f"RELEASE SAVEPOINT {savepoint}")
                    detail = {"code": exc.code, "account_id": rejected["account_id"],
                              "order_id": rejected["order_id"]}
                    result["blocked"].append(detail)
                    if exc.code in _TRANSIENT:
                        break
                    if exc.code not in _CANCEL_REJECTIONS:
                        raise
                    reason = "matching_rejected:" + exc.code
                    cancelled = self.exchange._cancel_locked(connection, rejected, reason)
                    result["cancelled_orders"].append(dict(cancelled, reason=reason))
                    continue
                # Other exceptions intentionally propagate so the encompassing
                # transaction rolls back all legs and any earlier batch trades.
                result["trades"].append(receipt)
                result["confirmed_trades"] += 1
            result["batch_exhausted"] = (result["confirmed_trades"] == max_matches
                                           or result["attempts"] == budget)
        return result
