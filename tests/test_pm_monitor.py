import json
import unittest
from copy import deepcopy
from pathlib import Path

from uta.pm_monitor import ACCOUNT, CM_OPEN, reconcile, _unique


class MonitorTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).parent / "fixtures/pm_cm.json").read_text())
        self.after = self.data["after"]
        self.orders = self.after[CM_OPEN]
        self.row = self.data["before"][CM_OPEN]["body"][0]

    def test_missing_is_not_cancellation(self):
        result = reconcile(**self.data)
        self.assertEqual(result["missing"], [("BTCUSD_PERP", 101)])
        self.assertEqual(result["state"], "REVIEW")
        self.assertEqual(result["open_count"], 0)
        self.assertEqual(result["metrics"], self.after[ACCOUNT]["body"])

    def test_identity_and_status(self):
        self.orders["body"] = [self.row, dict(self.row, symbol="ETHUSD_PERP")]
        self.assertEqual(reconcile(**self.data)["added"], [("ETHUSD_PERP", 101)])
        self.orders["body"][0] = dict(self.row, algoStatus="TRIGGERING")
        self.assertEqual(reconcile(**self.data)["status_changed"], [("BTCUSD_PERP", 101)])

    def test_complete_empty(self):
        self.data["before"][CM_OPEN]["body"] = []
        self.assertEqual(reconcile(**self.data)["state"], "COMPARED")

    def test_incomplete_or_incompatible_capture(self):
        for key, value in [("complete", 1), ("body", None), ("body", {}),
                           ("body", [self.row, self.row]), ("body", [{"orderId": 101}]),
                           ("body", [dict(self.row, algoId=True)]),
                           ("params", {"symbol": "BTCUSD_PERP"}),
                           ("captured_ms", 1201), ("captured_ms", 1001)]:
            with self.subTest(key=key, value=value):
                data = deepcopy(self.data)
                data["after"][CM_OPEN][key] = value
                result = reconcile(**data)
                self.assertEqual(result["state"], "UNKNOWN")
                self.assertIsNone(result["open_count"])

    def test_no_equity_fallback(self):
        for key in ("actualEquity", "accountEquity", "uniMMR"):
            for value in ("NaN", "Infinity", 1.0, None):
                data = deepcopy(self.data)
                data["after"][ACCOUNT]["body"][key] = value
                self.assertEqual(reconcile(**data)["state"], "UNKNOWN")

    def test_stale_or_wrong_account(self):
        self.data["max_age_ms"] = 199
        self.assertEqual(reconcile(**self.data)["reason"], "stale")
        self.data["max_age_ms"] = 200
        self.after["account_key"] = "synthetic-B"
        self.assertEqual(reconcile(**self.data)["state"], "UNKNOWN")

    def test_duplicate_json_key(self):
        with self.assertRaises(ValueError):
            json.loads('{"body": null, "body": []}', object_pairs_hook=_unique)
