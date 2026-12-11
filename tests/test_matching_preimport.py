"""Import-order regressions for native matching selection and scan fallback."""
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/matching_preimport_case.py"


class MatchingPreimportTests(unittest.TestCase):
    def run_case(self, mode):
        result = subprocess.run([sys.executable, str(FIXTURE), mode], cwd=ROOT,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_default_native_definition_still_selects_snapshot(self):
        result = self.run_case("native")
        self.assertTrue(result["snapshot_supported"])
        self.assertEqual(result["getter_calls"], [])

    def test_class_fill_extension_before_first_matching_import_preserves_scan_state(self):
        result = self.run_case("class-fill")
        self.assertTrue(result["initial_complete_states_equal"])
        self.assertTrue(result["results_equal"])
        self.assertTrue(result["final_complete_states_equal"])
        self.assertEqual([run["snapshot_supported"] for run in result["runs"]], [False, False])
        self.assertEqual([run["result"]["confirmed_trades"] for run in result["runs"]], [2, 2])
        self.assertEqual([run["verification"]["matches"] for run in result["runs"]], [2, 2])
        self.assertEqual([run["reconcile_status"] for run in result["runs"]], ["passed", "passed"])

    def test_preimport_property_replacement_is_rejected_without_invoking_getter(self):
        for mode in ("service-property", "added-service-property", "method-to-property"):
            with self.subTest(mode=mode):
                result = self.run_case(mode)
                self.assertFalse(result["snapshot_supported"])
                self.assertEqual(result["getter_calls"], [])

    def test_preimport_storage_ledger_and_audit_method_replacements_keep_scan(self):
        for mode in ("database-method", "ledger-method", "audit-method"):
            with self.subTest(mode=mode):
                result = self.run_case(mode)
                self.assertFalse(result["snapshot_supported"])
                self.assertEqual(result["getter_calls"], [])

    def test_matcher_property_addition_is_rejected_without_invoking_getter(self):
        result = self.run_case("matcher-property")
        self.assertFalse(result["snapshot_supported"])
        self.assertEqual(result["getter_calls"], [])

    def test_preimport_nonfunction_callable_constructor_imports_and_keeps_scan(self):
        result = self.run_case("callable-init")
        self.assertFalse(result["snapshot_supported"])
        self.assertEqual(result["getter_calls"], [])
