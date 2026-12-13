import unittest
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from decimal import (Inexact, MIN_EMIN, ROUND_DOWN, ROUND_UP, Rounded,
                     Subnormal, Underflow, localcontext)

from uta.liquidation import (ActionType, LiquidationController, Phase,
                             PositionReduction, TimedRisk, _above_recovery_threshold)


@dataclass(frozen=True)
class Risk:
    equity: D
    maintenance_margin: D


class LiquidationTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.controller = LiquidationController("acct")

    def snap(self, equity="100", mm="100", at=None, complete=True):
        return TimedRisk(Risk(D(equity), D(mm)), at or self.now, complete)

    def test_no_data_stale_and_invalid_are_blocked(self):
        for snap in (None, self.snap(at=self.now - timedelta(seconds=11)),
                     self.snap(at=self.now + timedelta(seconds=1)),
                     self.snap(complete=False), self.snap("NaN"), self.snap(mm="-1")):
            self.assertIsNone(self.controller.next_action(snap, now=self.now))
            self.assertEqual(self.controller.phase, Phase.BLOCKED)
            self.assertFalse(self.controller.trading_allowed)

    def test_cancel_then_reduce_and_recover_with_new_snapshots(self):
        c = self.controller
        cancel = c.next_action(self.snap(), now=self.now)
        self.assertEqual(cancel.kind, ActionType.CANCEL_ALL_ORDERS)
        self.assertEqual(c.next_action(self.snap(), now=self.now), cancel)
        self.assertFalse(c.acknowledge(cancel.action_id, success=False, now=self.now))
        self.assertTrue(c.acknowledge(cancel.action_id, success=True, now=self.now))
        self.assertFalse(c.acknowledge(cancel.action_id, success=True, now=self.now))
        # Snapshot before the acknowledgement cannot be used for a new action.
        self.assertIsNone(c.next_action(self.snap(), now=self.now))
        t = self.now + timedelta(seconds=1)
        reduction = PositionReduction("BTC-PERP", D("-2"), D("0.5"))
        action = c.next_action(self.snap(at=t), now=t, reduction=reduction)
        self.assertEqual((action.kind, action.side, action.quantity, action.reduce_only),
                         (ActionType.REDUCE_POSITION, "buy", D("0.5"), True))
        self.assertTrue(c.acknowledge(action.action_id, success=True, now=t))
        t2 = t + timedelta(seconds=1)
        self.assertIsNone(c.next_action(self.snap("111", at=t2), now=t2))
        self.assertEqual(c.phase, Phase.RECOVERED)
        self.assertTrue(c.trading_allowed)

    def test_recovery_buffer_and_position_bounds(self):
        c = self.controller
        a = c.next_action(self.snap(), now=self.now)
        c.acknowledge(a.action_id, success=True, now=self.now)
        t = self.now + timedelta(seconds=1)
        self.assertIsNone(c.next_action(self.snap("105", at=t), now=t))
        self.assertEqual(c.phase, Phase.REDUCE_EXPOSURE)
        self.assertFalse(c.trading_allowed)
        with self.assertRaises(ValueError):
            c.next_action(self.snap("105", at=t), now=t,
                          reduction=PositionReduction("BTC", D("1"), D("2")))

    def test_recovery_threshold_uses_exact_product(self):
        c = self.controller
        cancel = c.next_action(self.snap(), now=self.now)
        c.acknowledge(cancel.action_id, success=True, now=self.now)
        t = self.now + timedelta(seconds=1)

        # The exact threshold is 101.2 at this maintenance margin.
        with localcontext() as ctx:
            ctx.prec = 2
            for equity in ("101.19", "101.2"):
                with self.subTest(equity=equity):
                    self.assertIsNone(c.next_action(self.snap(equity, "92", at=t), now=t))
                    self.assertEqual(c.phase, Phase.REDUCE_EXPOSURE)
                    self.assertFalse(c.trading_allowed)
            self.assertIsNone(c.next_action(self.snap("101.201", "92", at=t), now=t))
        self.assertEqual(c.phase, Phase.RECOVERED)
        self.assertTrue(c.trading_allowed)

    def test_reduction_uses_exact_absolute_position_size(self):
        c = self.controller
        cancel = c.next_action(self.snap(), now=self.now)
        c.acknowledge(cancel.action_id, success=True, now=self.now)
        t = self.now + timedelta(seconds=1)

        with localcontext() as ctx:
            ctx.prec = 2
            with self.assertRaisesRegex(ValueError, "invalid position reduction"):
                c.next_action(self.snap(at=t), now=t,
                              reduction=PositionReduction("BTC", D("-1.96"), D("1.97")))
            action = c.next_action(self.snap(at=t), now=t,
                                   reduction=PositionReduction("BTC", D("-1.96"), D("1.96")))
        self.assertEqual((action.side, action.quantity, action.reduce_only), ("buy", D("1.96"), True))

    def test_recovery_comparison_preserves_caller_context(self):
        t = self.now + timedelta(seconds=1)
        for rounding in (ROUND_DOWN, ROUND_UP):
            for equity, recovered in (("101.19", False), ("101.2", False), ("101.201", True)):
                with self.subTest(rounding=rounding, equity=equity), localcontext() as ctx:
                    ctx.prec = 2
                    ctx.rounding = rounding
                    ctx.Emin, ctx.Emax = -1, 1
                    for signal in (Inexact, Rounded, Subnormal, Underflow):
                        ctx.traps[signal] = True
                    ctx.clear_flags()
                    ctx.flags[Inexact] = True
                    before = (ctx.prec, ctx.rounding, ctx.Emin, ctx.Emax,
                              dict(ctx.traps), dict(ctx.flags))
                    c = LiquidationController("context")
                    cancel = c.next_action(self.snap(), now=self.now)
                    c.acknowledge(cancel.action_id, success=True, now=self.now)
                    self.assertIsNone(c.next_action(self.snap(equity, "92", at=t), now=t))
                    self.assertEqual(c.phase, Phase.RECOVERED if recovered else Phase.REDUCE_EXPOSURE)
                    self.assertEqual(c.trading_allowed, recovered)
                    self.assertEqual((ctx.prec, ctx.rounding, ctx.Emin, ctx.Emax,
                                      dict(ctx.traps), dict(ctx.flags)), before)

    def test_controller_rejects_below_supported_exponent_range(self):
        c = self.controller
        cancel = c.next_action(self.snap(), now=self.now)
        c.acknowledge(cancel.action_id, success=True, now=self.now)
        t = self.now + timedelta(seconds=1)
        exponent = MIN_EMIN - 10
        margin = D((0, (1,), exponent))
        for digits, offset in (((1,), 0), ((1, 0, 9), -2),
                               ((1, 1), -1), ((1, 1, 1), -2)):
            equity = D((0, digits, exponent + offset))
            with self.subTest(equity=equity):
                self.assertIsNone(c.next_action(self.snap(equity, margin, at=t), now=t))
                self.assertEqual(c.phase, Phase.BLOCKED)
                self.assertFalse(c.trading_allowed)
                self.assertEqual(c._last_observed_at, self.now)
        # Rejected snapshots cannot advance the accepted observation time.
        self.assertIsNone(c.next_action(self.snap("120", at=t), now=t))
        self.assertEqual(c.phase, Phase.RECOVERED)
        self.assertTrue(c.trading_allowed)

    def test_comparison_kernel_below_context_exponent_range(self):
        exponent = MIN_EMIN - 10
        margin = D((0, (1,), exponent))
        for digits, offset, recovered in (((1,), 0, False),
                                          ((1, 0, 9), -2, False),
                                          ((1, 1), -1, False),
                                          ((1, 1, 1), -2, True)):
            equity = D((0, digits, exponent + offset))
            with self.subTest(equity=equity):
                self.assertEqual(_above_recovery_threshold(equity, margin, D("1.10")),
                                 recovered)

    def test_recovery_comparison_matches_exact_rational_reference(self):
        from fractions import Fraction

        values = ("-1", "0", "1e-100", "1.000000000000000000000000000000000000001",
                  "92", "101.19", "101.2", "101.201", "9.999999999999999999e99")
        for equity in map(D, values):
            for margin in map(D, values[1:]):
                for buffer in map(D, ("1", "1.10", "1.00000000000000000000000001", "1e100")):
                    with self.subTest(equity=equity, margin=margin, buffer=buffer):
                        expected = Fraction(equity) > Fraction(margin) * Fraction(buffer)
                        self.assertEqual(_above_recovery_threshold(equity, margin, buffer), expected)

    def test_stale_data_does_not_discard_pending_action(self):
        c = self.controller
        a = c.next_action(self.snap(), now=self.now)
        later = self.now + timedelta(seconds=20)
        self.assertIsNone(c.next_action(self.snap(), now=later))
        self.assertEqual(c.phase, Phase.BLOCKED)
        self.assertEqual(c.next_action(self.snap(at=later), now=later), a)
        self.assertFalse(c.trading_allowed)

    def test_unknown_ack_fails_and_healthy_can_trade(self):
        c = self.controller
        self.assertIsNone(c.next_action(self.snap("120"), now=self.now))
        self.assertTrue(c.trading_allowed)
        with self.assertRaises(ValueError):
            c.acknowledge("unknown", success=True, now=self.now)

if __name__ == '__main__':
    unittest.main()
