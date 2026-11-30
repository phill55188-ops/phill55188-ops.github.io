import hashlib
import importlib
import json
import pathlib
import sys
import tempfile
import unittest
import pandas as pd

ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


class RunnerTests(unittest.TestCase):
    def test_actual_paired_execution_preserves_old_source_and_records_both_versions(self):
        try: runner=importlib.import_module('refill_dual.runner')
        except ModuleNotFoundError: self.fail('refill_dual.runner implementation is missing')
        old=(ROOT/'backtest.py').read_bytes()
        targets=json.loads((ROOT/'refill_dual/current22.json').read_text())['targets']
        rows=[dict(ticker=t,date=str(d.date()),open=100.,high=101.,low=99.,close=100.,volume=100.)
              for t in targets for d in pd.bdate_range('2024-10-01','2025-03-31')]
        with tempfile.TemporaryDirectory() as temp:
            src=pathlib.Path(temp)/'input';src.mkdir();out=pathlib.Path(temp)/'out'
            pd.DataFrame(rows).to_csv(src/'daily.csv',index=False)
            result=runner.run_comparison(src,out,dict(as_of='2025-04-01',start='2025-01-01',initial=100.,monthly=100.,fee=0.,include_sensitivity=False))
            names={r['scenario_id'] for r in result['scenarios']}
            self.assertEqual(names,{'OLD_NEUTRAL_NONCHART','NEW_V171_NEUTRAL_NONCHART','NEW_V171_STRICT_EVIDENCE'})
            for row in result['scenarios']:
                self.assertAlmostEqual(row['performance']['total_return'],0.,places=12)
                self.assertAlmostEqual(row['performance']['metrics']['ending_value'],300.,places=9)
                self.assertEqual(row['execution_status'],'EXECUTED')
                self.assertFalse(row['faithful_policy_acceptance'])
                self.assertTrue((out/row['scenario_id']/'result.json').is_file())
            self.assertTrue((out/'comparison.json').is_file())
            self.assertTrue((out/'input_manifest.json').is_file())
            self.assertEqual(result['old_core_sha256'],hashlib.sha256(old).hexdigest())
        self.assertEqual((ROOT/'backtest.py').read_bytes(),old)


if __name__=='__main__': unittest.main()
