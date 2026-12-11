"""Pure scope checks; no UTA import, SQL, profile or component execution."""
import cProfile
import importlib.util
import json
from hashlib import sha256
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


PATH = Path(__file__).resolve().parent.parent/'benchmarks/profile_cache_config_short.py'
PLAN = PATH.parent/'plans/20261211-cache-config/plan.json'


def controller():
    spec = importlib.util.spec_from_file_location('cache_config_pure_subject',PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CacheConfigPureTests(unittest.TestCase):
    def test_import_cannot_connect_spawn_profile_or_import_uta(self):
        before = {n for n in sys.modules if n == 'uta' or n.startswith('uta.')}
        with patch.object(sqlite3,'connect',side_effect=AssertionError('SQL forbidden')), \
                patch.object(subprocess,'Popen',side_effect=AssertionError('spawn forbidden')), \
                patch.object(cProfile,'Profile',side_effect=AssertionError('profile forbidden')):
            controller()
        self.assertEqual(before,{n for n in sys.modules if n == 'uta' or n.startswith('uta.')})

    def test_plan_is_exact_and_rejects_changed_bytes(self):
        module = controller()
        plan = module.load_plan(PLAN,module.PLAN_SHA)
        self.assertEqual(plan['variants'],[[0,0],[64,0],[0,2],[64,2]])
        self.assertEqual(plan['bounds']['logical_data_bytes_max'],16*1024*1024)
        self.assertEqual(plan['bounds']['files_max'],256)
        self.assertEqual(plan['bounds']['total_active_wall_seconds'],120)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'plan.json';path.write_bytes(PLAN.read_bytes()+b' ')
            with self.assertRaises(RuntimeError): module.load_plan(path,module.PLAN_SHA)

    def test_projection_keeps_finance_time_and_event_payloads(self):
        module = controller()
        def state(capacities):
            payload = module.canonical({'execution_options':{'reserve_cache_size':capacities[0],'market_cache_size':capacities[1]},'fee_rate':'0.0004'})
            tables = {name:[] for name in module.EXPECTED_TABLES}
            tables['uta_risk_policies'] = [{'policy_id':'policy:'+sha256(payload.encode()).hexdigest(),'payload':payload}]
            tables['ledger_balances'] = [{'account':'customer:a','asset':'USD','units':'1'}]
            tables['uta_events'] = [{'created_at':'fixed','payload':'{"quantity":"1"}'}]
            return {'schema':[],'tables':tables,'ledger_verified':0,'autoincrement_sequence':[]}
        first,second = state((0,0)),state((64,2))
        expected = module.audit_and_projection(first,(0,0))
        self.assertEqual(expected,module.audit_and_projection(second,(64,2)))
        for table,column,value in [('ledger_balances','units','2'),('uta_events','created_at','later'),('uta_events','payload','{"quantity":"2"}')]:
            changed = json.loads(json.dumps(second));changed['tables'][table][0][column] = value
            self.assertNotEqual(expected,module.audit_and_projection(changed,(64,2)))
        second['tables']['uta_risk_policies'][0]['policy_id'] = 'policy:'+'0'*64
        with self.assertRaises(RuntimeError): module.audit_and_projection(second,(64,2))

    def test_manual_units_do_not_count_fill_legs_as_trades(self):
        from fractions import Fraction as F
        plan = json.loads(PLAN.read_text())
        expected = plan['expected_finance']
        self.assertEqual(F(expected['reserve_each']),F(100)*F('.1')+F(100)*F('.0004'))
        self.assertEqual(F(expected['reserve_total']),12*F(expected['reserve_each']))
        self.assertEqual(expected['paired_fills'],2*expected['unique_trades'])
        self.assertEqual(F(expected['total_fees']),16*F(100)*F('.0004'))
        self.assertEqual(F(expected['customer_balance_each']),F(1000000)-8*F('.04'))


if __name__ == '__main__': unittest.main()
