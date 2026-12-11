"""Pure controller/plan checks only; no UTA, SQL or workload execution."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


PATH = Path(__file__).resolve().parent.parent/'benchmarks/profile_components_short.py'
PLAN = PATH.parent/'plans/20261211-component-short/plan.json'


def controller():
    spec = importlib.util.spec_from_file_location('component_profile_pure_subject', PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ComponentProfilePureTests(unittest.TestCase):
    def test_import_does_not_connect_spawn_or_import_UTA(self):
        before = {name for name in sys.modules if name == 'uta' or name.startswith('uta.')}
        with patch.object(sqlite3, 'connect', side_effect=AssertionError('SQL forbidden')), patch.object(subprocess, 'Popen', side_effect=AssertionError('spawn forbidden')):
            controller()
        self.assertEqual(before, {name for name in sys.modules if name == 'uta' or name.startswith('uta.')})

    def test_exact_plan_digest_and_changed_bytes_fail_closed(self):
        module = controller()
        self.assertEqual(module.load_plan(PLAN, module.PLAN_SHA)['financial_source_commit'], module.BASELINE)
        with self.assertRaises(RuntimeError):
            module.load_plan(PLAN, '0'*64)
        with tempfile.TemporaryDirectory() as directory:
            altered = Path(directory)/'plan.json'
            altered.write_bytes(PLAN.read_bytes()+b' ')
            with self.assertRaises(RuntimeError):
                module.load_plan(altered, module.PLAN_SHA)

    def test_independent_hand_finance_and_units_in_plan(self):
        from fractions import Fraction as F
        plan = json.loads(PLAN.read_text())
        admission = plan['phases'][1]['expected']
        self.assertEqual(F(admission['reserve_each_accepted']), F(100)*F('0.1')+F(100)*F('.0004'))
        self.assertEqual(F(admission['total_reserve']), 12*F('10.04'))
        self.assertLess(F(1), F('10.04'))
        matching = plan['phases'][4]['expected']
        self.assertEqual(matching['paired_fills'], 2*matching['unique_confirmed_trades'])
        self.assertEqual(F(matching['total_fees']), 16*F(100)*F('.0004'))
        self.assertEqual(F(matching['customer_balance_each']), F(1000000)-8*F('.04'))
        self.assertEqual(matching['journal_events'], 2+16)
        self.assertEqual(matching['journal_postings'], 2*matching['journal_events'])

    def test_commit_is_distinct_and_cumulative_is_not_a_group_input(self):
        module = controller()
        self.assertEqual(module.group_function('~', "<method 'commit' of 'sqlite3.Connection' objects>"), 'sqlite_commit_api_native_when_distinct')
        self.assertEqual(module.group_function('~', "<method 'execute' of 'sqlite3.Connection' objects>"), 'sqlite_execute_fetch_other_native')
        self.assertEqual(module.group_function('/stdlib/fractions.py', '__add__'), 'reference_arithmetic')
        self.assertEqual(module.group_function('/source/uta/service.py', '_risk'), 'risk_reserve_python')
        self.assertEqual(module.group_function('~', '<built-in method builtins.sorted>'), 'other')


if __name__ == '__main__':
    unittest.main()
