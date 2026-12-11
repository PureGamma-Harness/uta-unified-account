"""Hand-specified historical dispatch boundaries; no clocks or real actions."""
from copy import deepcopy
import unittest

from uta import funding_hold_pure as h
from funding_hold_target_adapter_v3 import decode_request, evaluate
from reference_funding_hold_d1_v3 import load_request, evaluate_request
from test_funding_hold_contract_boundaries_v3 import record, request, response, wire


class HistoricalDispatchDeadlineTests(unittest.TestCase):
    def test_constructor_refuses_deadline_or_later_even_after_default_review(self):
        action = h.ActionKey(h.Scope("synthetic-authority", "gen-1", "synthetic-account", 2, "USD"), "allocation-0")
        policy = h.WaitPolicy(1, "synthetic-wait-30s-q4", "TRUSTED_UTC_PERSISTENT_HIGH_WATERMARK",
                              30000000, 5000000, 4, "DEFAULT_REVIEW_PRESERVE_DEBT_FREEZE_AND_OUTBOX")
        for last in (30000000, 30000001):
            for default in (False, True):
                with self.subTest(last=last, default=default):
                    with self.assertRaisesRegex(h.HoldError, "dispatch_time_inconsistent"):
                        h.WaitRecord(action, policy, 1, 0, 30000000, last, 1, last, default)

    def test_preview_rejects_complete_late_history_in_both_front_doors(self):
        for last in (30000000, 30000001):
            for default in (False, True):
                item = record()
                item.update(observed_highwater_us=last, last_dispatch_us=last, default_review=default)
                q = request(item, last, False, "HISTORICAL-LATE-DISPATCH")
                raw = wire(q)
                for name, loader, evaluator in (("reference", load_request, evaluate_request),
                                                 ("target", decode_request, evaluate)):
                    with self.subTest(last=last, default=default, implementation=name):
                        decoded = loader(raw)
                        self.assertEqual(wire(evaluator(decoded)), wire(response(q, "REJECT")))
                        self.assertEqual(wire(decoded), raw)
                self.assertEqual(wire(q), raw)

    def test_wait_collection_cannot_launder_a_late_dispatch(self):
        for last in (30000000, 30000001):
            item = record()
            item.update(observed_highwater_us=last, last_dispatch_us=last, default_review=True)
            q = {"schema": 3, "case_id": "HISTORICAL-LATE-COLLECTION", "op": "wait_records",
                 "input": {"records": [item]}}
            raw = wire(q)
            for name, loader, evaluator in (("reference", load_request, evaluate_request),
                                             ("target", decode_request, evaluate)):
                with self.subTest(last=last, implementation=name):
                    decoded = loader(raw)
                    self.assertEqual(wire(evaluator(decoded)), wire(response(q, "REJECT")))
                    self.assertEqual(wire(decoded), raw)

    def test_legal_last_dispatch_survives_late_observation_without_extra_query(self):
        for last in (0, 29999999):
            for now in (30000000, 30000001):
                for dispatch in (False, True):
                    item = record()
                    item.update(observed_highwater_us=last, last_dispatch_us=last)
                    q = request(item, now, dispatch, "LEGAL-HISTORY-LATE-OBSERVATION")
                    updated = deepcopy(item)
                    updated.update(revision=2, observed_highwater_us=now, default_review=True)
                    expected = response(q, "OK", {"record": updated, "outcome": "DEFAULT_REVIEW",
                        "query_counted": False, "holds_unchanged": True, "activation_permission": False})
                    for name, loader, evaluator in (("reference", load_request, evaluate_request),
                                                     ("target", decode_request, evaluate)):
                        with self.subTest(last=last, now=now, dispatch=dispatch, implementation=name):
                            decoded = loader(wire(q))
                            self.assertEqual(wire(evaluator(decoded)), wire(expected))
                            self.assertEqual(wire(decoded), wire(q))

    def test_historical_boundary_remains_exact_at_int64_time_limit(self):
        action = h.ActionKey(h.Scope("synthetic-authority", "gen-1", "synthetic-account", 2, "USD"), "allocation-0")
        policy = h.WaitPolicy(1, "synthetic-wait-30s-q4", "TRUSTED_UTC_PERSISTENT_HIGH_WATERMARK",
                              30000000, 5000000, 4, "DEFAULT_REVIEW_PRESERVE_DEBT_FREEZE_AND_OUTBOX")
        deadline = 9223372036854775807
        accepted = h.WaitRecord(action, policy, 1, deadline - 30000000, deadline,
                                deadline, 1, deadline - 1, False)
        result = h.preview_wait(accepted, now_us=deadline, expected_revision=1,
                                expected_policy_digest=policy.digest, dispatch_query=True)
        self.assertEqual((result.outcome, result.query_counted, result.record.attempts,
                          result.record.last_dispatch_us, result.record.revision),
                         ("DEFAULT_REVIEW", False, 1, deadline - 1, 2))
        with self.assertRaisesRegex(h.HoldError, "dispatch_time_inconsistent"):
            h.WaitRecord(action, policy, 1, deadline - 30000000, deadline, deadline, 1, deadline, True)
