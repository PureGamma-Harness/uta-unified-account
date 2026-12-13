"""Public risk and persisted receipts must not inherit mutable Decimal defaults."""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import DefaultContext, Decimal as D, ROUND_DOWN, ROUND_UP, getcontext, localcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from uta.models import Account, AssetSpec, InstrumentSpec, Position
from uta.portfolio import calculate_portfolio
from uta.risk import calculate_risk, check_order
from uta.simulator import Simulator


def context_state(context):
    return (context.prec, context.rounding, context.Emin, context.Emax,
            context.capitals, context.clamp, dict(context.flags), dict(context.traps))


class RiskContextTests(unittest.TestCase):
    @contextmanager
    def changed_defaults(self, strict):
        saved = DefaultContext.copy()
        try:
            DefaultContext.prec = 2
            DefaultContext.rounding = ROUND_UP
            DefaultContext.Emin, DefaultContext.Emax = 0, 1
            DefaultContext.capitals, DefaultContext.clamp = 0, 1
            for signal in DefaultContext.traps:
                DefaultContext.traps[signal] = strict
                DefaultContext.flags[signal] = True
            with localcontext() as current:
                current.prec = 2
                current.rounding = ROUND_DOWN
                current.Emin, current.Emax = -1, 1
                for signal in current.traps:
                    current.traps[signal] = True
                    current.flags[signal] = True
                before = context_state(DefaultContext), context_state(current)
                yield
                self.assertEqual((context_state(DefaultContext), context_state(getcontext())), before)
        finally:
            for field in ('prec', 'rounding', 'Emin', 'Emax', 'capitals', 'clamp', 'flags', 'traps'):
                setattr(DefaultContext, field, getattr(saved, field))

    def test_risk_ratio_keeps_34_digits_half_even_and_finite_exponents(self):
        cases = (
            ('1', '3', '1', '0.3333333333333333333333333333333333'),
            ('1e100', '1', '1e-100', '1.000000000000000000000000000000000E+200'),
            ('1e-100', '1', '1e100', '1E-200'),
            ('1.0000000000000000000000000000000005', '1', '1',
             '1.000000000000000000000000000000000'),
            ('1.0000000000000000000000000000000015', '1', '1',
             '1.000000000000000000000000000000002'),
        )
        assets = {'USD': AssetSpec(D(1), D(1))}
        for strict in (True, False):
            with self.subTest(strict=strict), self.changed_defaults(strict):
                for balance, quantity, mark, expected in cases:
                    with self.subTest(balance=balance, quantity=quantity, mark=mark):
                        account = Account({'USD': D(balance)}, {'X': Position('X', D(quantity), D(mark))})
                        specs = {'X': InstrumentSpec(D(mark), D(1), D(1))}
                        result = calculate_risk(account, assets, specs)
                        self.assertEqual(result.equity, D(balance))
                        self.assertEqual(str(result.margin_ratio), expected)

    def test_order_and_portfolio_use_the_same_fixed_ratio_context(self):
        account = Account({'USD': D(1)}, {'BTC-PERP': Position('BTC-PERP', D(3), D(1))})
        assets = {'USD': AssetSpec(D(1), D(1))}
        specs = {'BTC-PERP': InstrumentSpec(D(1), D(1), D(1))}
        for strict in (True, False):
            with self.subTest(strict=strict), self.changed_defaults(strict):
                risk = calculate_portfolio(account, assets, specs)
                self.assertEqual(risk.maintenance_margin, D(3))
                self.assertEqual(risk.margin_ratio, D('0.3333333333333333333333333333333333'))
                order = check_order(account, assets, specs, symbol='BTC-PERP',
                                    quantity=D('0.1'), execution_price=D(1), fee_rate=D('0.001'))
                self.assertFalse(order.accepted)
                self.assertEqual(order.projected_equity, D('0.9999'))
                self.assertEqual(order.projected_initial_margin, D('3.1'))
                self.assertEqual(order.projected_available_margin, D('-2.1001'))

    def test_simulator_fill_receipts_and_replay_survive_changed_defaults(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)

        def exercise(path):
            sim = Simulator(path, clock=lambda: now)
            initial = sim.bootstrap('account')
            commands = (
                ('order', {'type': 'place_order', 'symbol': 'BTC-PERP', 'quantity': '0.03',
                           'limit_price': '60001', 'fee_rate': '0'}),
                ('first', {'type': 'fill_order', 'order_id': 'order', 'quantity': '0.01', 'price': '60000'}),
                ('last', {'type': 'fill_order', 'order_id': 'order', 'quantity': '0.02', 'price': '60001'}),
            )
            receipts = [sim.execute('account', name, version, command)
                        for version, (name, command) in enumerate(commands)]
            self.assertEqual(sim.execute('account', 'last', 2, commands[-1][1]), receipts[-1])
            reopened = Simulator(path, clock=lambda: now)
            return (initial, receipts, reopened.view('account'), reopened.verify_replay('account'),
                    [event['version'] for event in reopened.events('account')])

        with TemporaryDirectory() as directory:
            base = Path(directory)
            expected = exercise(base / 'baseline.sqlite3')
            self.assertEqual(expected[2]['state']['positions']['BTC-PERP']['entry_price'],
                             '60000.66666666666666666666666666667')
            for strict in (True, False):
                with self.subTest(strict=strict), self.changed_defaults(strict):
                    self.assertEqual(exercise(base / f'changed-{strict}.sqlite3'), expected)


if __name__ == '__main__':
    unittest.main()
