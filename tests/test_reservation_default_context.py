"""DefaultContext changes and arithmetic failures must not corrupt reservations."""
from decimal import (Context, Decimal as D, DecimalException, DefaultContext,
                     DivisionByZero, Inexact, InvalidOperation, Overflow,
                     ROUND_DOWN, ROUND_HALF_EVEN, ROUND_UP, Subnormal, localcontext)
from functools import partial
import unittest
from unittest.mock import patch

from uta.reservations import BookSnapshot, ReservationBook


class ReservationDefaultContextTests(unittest.TestCase):
    @staticmethod
    def context_state(context):
        return (context.prec, context.rounding, context.Emin, context.Emax,
                context.capitals, context.clamp, dict(context.traps), dict(context.flags))

    @staticmethod
    def restore_context(target, saved):
        for name in ("prec", "rounding", "Emin", "Emax", "capitals", "clamp"):
            setattr(target, name, getattr(saved, name))
        target.traps = dict(saved.traps)
        target.flags = dict(saved.flags)

    @staticmethod
    def fixture(operation):
        if operation == "reserve":
            book = ReservationBook(D(1))
            call = partial(book.reserve, "one", D("0.1"), expected_version=0)
            expected = BookSnapshot(1, D(1), D("0.1"), D("0.9"))
        elif operation == "release":
            book = ReservationBook(D(1))
            book.reserve("one", D("0.6"), expected_version=0)
            book.reserve("two", D("0.3"), expected_version=1)
            call = partial(book.release, "one", expected_version=2)
            expected = BookSnapshot(3, D(1), D("0.3"), D("0.7"))
        elif operation == "snapshot":
            book = ReservationBook(D(1000))
            book.reserve("one", D("0.125"), expected_version=0)
            call = book.snapshot
            expected = BookSnapshot(1, D(1000), D("0.125"), D("999.875"))
        else:
            book = ReservationBook(D(1))
            book.reserve("one", D("0.2"), expected_version=0)
            call = partial(book.update_capacity, D(1000), expected_version=1)
            expected = BookSnapshot(2, D(1000), D("0.2"), D("999.8"))
        return book, call, expected

    def assert_accounting(self, book, expected):
        self.assertEqual(book.snapshot(), expected)
        held = sum((item.amount for item in book._entries.values() if item.active), D(0))
        self.assertEqual(expected.reserved, held)

    def test_mutated_default_context_is_isolated_and_preserved(self):
        saved = DefaultContext.copy()
        self.addCleanup(self.restore_context, DefaultContext, saved)
        profiles = ((0, 1, 0, ROUND_DOWN), (-18, 18, 1, ROUND_UP))
        for emin, emax, clamp, rounding in profiles:
            for operation in ("reserve", "release", "snapshot", "update_capacity"):
                with self.subTest(Emin=emin, Emax=emax, clamp=clamp, operation=operation):
                    book, call, expected = self.fixture(operation)
                    # Keep the current context ordinary: only DefaultContext is hostile.
                    caller_context = Context(
                        prec=28, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
                        capitals=1, clamp=0, flags=[],
                        traps=[DivisionByZero, InvalidOperation, Overflow])
                    with localcontext(caller_context) as caller:
                        caller.flags[Inexact] = True
                        before = self.context_state(caller)
                        DefaultContext.prec, DefaultContext.rounding = 2, rounding
                        DefaultContext.Emin, DefaultContext.Emax = emin, emax
                        DefaultContext.capitals, DefaultContext.clamp = 0, clamp
                        for signal in DefaultContext.traps:
                            DefaultContext.traps[signal] = True
                            DefaultContext.flags[signal] = True
                        defaults_before = self.context_state(DefaultContext)
                        error, result = None, None
                        try:
                            try:
                                result = call()
                            except DecimalException as exc:
                                error = exc
                            self.assertEqual(self.context_state(caller), before)
                            self.assertEqual(self.context_state(DefaultContext), defaults_before)
                        finally:
                            self.restore_context(DefaultContext, saved)
                    self.assertIsNone(error, f"DefaultContext escaped into {operation}: {error!r}")
                    self.assert_accounting(book, expected)
                    if operation in ("snapshot", "update_capacity"):
                        self.assertEqual(result, expected)
                    elif operation == "reserve":
                        self.assertTrue(result.active)
                        self.assertEqual(book.reserve("one", D("0.1"), expected_version=0), result)
                    else:
                        self.assertFalse(result.active)
                        self.assertEqual(book.release("one", expected_version=0), result)
                        self.assertEqual(book.reserve("one", D("0.6"), expected_version=0), result)
                    self.assert_accounting(book, expected)
        self.assertEqual(self.context_state(DefaultContext), self.context_state(saved))

    def test_arithmetic_failure_preserves_entries_totals_capacity_and_version(self):
        for operation in ("reserve", "release", "snapshot", "update_capacity"):
            with self.subTest(operation=operation):
                book, call, _ = self.fixture(operation)
                before = book.snapshot(), dict(book._entries)
                narrow = Context(
                    prec=80, rounding=ROUND_HALF_EVEN, Emin=0, Emax=1,
                    capitals=1, clamp=0, flags=[], traps=[Subnormal, Overflow])
                # Force an arithmetic failure even after production context isolation.
                # Use the real decimal.localcontext to avoid recursively calling the patch.
                with patch("uta.reservations.localcontext", side_effect=lambda *args: localcontext(narrow)):
                    with self.assertRaises(DecimalException):
                        call()
                self.assertEqual((book.snapshot(), book._entries), before)
                self.assert_accounting(book, before[0])


if __name__ == "__main__":
    unittest.main()
