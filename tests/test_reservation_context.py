"""Reservation accounting must not depend on the caller's Decimal context."""
from decimal import (Clamped, Decimal as D, DecimalException, Inexact, Overflow,
                     ROUND_DOWN, ROUND_UP, Rounded, Subnormal, Underflow, localcontext)
import unittest

from uta.reservations import BookSnapshot, InsufficientMargin, ReservationBook


class ReservationContextTests(unittest.TestCase):
    @staticmethod
    def context_state(context):
        return (context.prec, context.rounding, context.Emin, context.Emax,
                context.capitals, context.clamp, dict(context.traps), dict(context.flags))

    def invoke(self, operation, rounding):
        with localcontext() as context:
            context.prec = 2
            context.rounding = rounding
            context.Emin, context.Emax = 0, 1
            context.clamp = 1
            for signal in (Clamped, Inexact, Overflow, Rounded, Subnormal, Underflow):
                context.traps[signal] = True
            context.clear_flags()
            context.flags[Inexact] = True
            before = self.context_state(context)
            result, error = None, None
            try:
                result = operation()
            except DecimalException as exc:
                error = exc
            finally:
                self.assertEqual(self.context_state(context), before)
        self.assertIsNone(error, f"caller context escaped into reservation arithmetic: {error!r}")
        return result

    def assert_accounting(self, book, expected):
        self.assertEqual(book.snapshot(), expected)
        held = sum((entry.amount for entry in book._entries.values() if entry.active), D(0))
        self.assertEqual(book.snapshot().reserved, held)

    def test_reserve_keeps_entries_total_and_version_consistent_with_subnormal_traps(self):
        for rounding in (ROUND_DOWN, ROUND_UP):
            with self.subTest(rounding=rounding):
                book = ReservationBook(D(1))
                first = self.invoke(lambda: book.reserve("one", D("0.1"), expected_version=0), rounding)
                self.assertTrue(first.active)
                self.assert_accounting(book, BookSnapshot(1, D(1), D("0.1"), D("0.9")))
                self.assertEqual(self.invoke(
                    lambda: book.reserve("one", D("0.1"), expected_version=0), rounding), first)
                self.invoke(lambda: book.reserve("two", D("0.9"), expected_version=1), rounding)
                self.assert_accounting(book, BookSnapshot(2, D(1), D(1), D(0)))
                before = book.snapshot(), dict(book._entries)
                with self.assertRaises(InsufficientMargin):
                    self.invoke(lambda: book.reserve("extra", D("0.01"), expected_version=2), rounding)
                self.assertEqual((book.snapshot(), book._entries), before)

    def test_release_keeps_entries_total_and_version_consistent_with_subnormal_traps(self):
        for rounding in (ROUND_DOWN, ROUND_UP):
            with self.subTest(rounding=rounding):
                book = ReservationBook(D(1))
                book.reserve("one", D("0.6"), expected_version=0)
                book.reserve("two", D("0.3"), expected_version=1)
                released = self.invoke(lambda: book.release("one", expected_version=2), rounding)
                self.assertFalse(released.active)
                self.assert_accounting(book, BookSnapshot(3, D(1), D("0.3"), D("0.7")))
                self.assertEqual(self.invoke(lambda: book.release("one", expected_version=0), rounding), released)
                self.assertEqual(self.invoke(
                    lambda: book.reserve("one", D("0.6"), expected_version=0), rounding), released)
                self.invoke(lambda: book.release("two", expected_version=3), rounding)
                self.assert_accounting(book, BookSnapshot(4, D(1), D(0), D(1)))

    def test_snapshot_ignores_caller_exponent_limits_without_mutation(self):
        for rounding in (ROUND_DOWN, ROUND_UP):
            with self.subTest(rounding=rounding):
                book = ReservationBook(D(1000))
                book.reserve("one", D("0.125"), expected_version=0)
                before = book.snapshot(), dict(book._entries)
                self.assertEqual(self.invoke(book.snapshot, rounding),
                                 BookSnapshot(1, D(1000), D("0.125"), D("999.875")))
                self.assertEqual((book.snapshot(), book._entries), before)

    def test_capacity_updates_return_exact_snapshots_with_caller_traps(self):
        for rounding in (ROUND_DOWN, ROUND_UP):
            with self.subTest(rounding=rounding):
                book = ReservationBook(D(1))
                book.reserve("one", D("0.2"), expected_version=0)
                grown = self.invoke(lambda: book.update_capacity(D(1000), expected_version=1), rounding)
                self.assertEqual(grown, BookSnapshot(2, D(1000), D("0.2"), D("999.8")))
                shrunk = self.invoke(lambda: book.update_capacity(D("0.1"), expected_version=2), rounding)
                self.assertEqual(shrunk, BookSnapshot(3, D("0.1"), D("0.2"), D("-0.1")))
                self.assert_accounting(book, shrunk)
                before = book.snapshot(), dict(book._entries)
                with self.assertRaises(InsufficientMargin):
                    self.invoke(lambda: book.reserve("extra", D("0.01"), expected_version=3), rounding)
                self.assertEqual((book.snapshot(), book._entries), before)
                self.invoke(lambda: book.release("one", expected_version=3), rounding)
                self.assert_accounting(book, BookSnapshot(4, D("0.1"), D(0), D("0.1")))


if __name__ == "__main__":
    unittest.main()
