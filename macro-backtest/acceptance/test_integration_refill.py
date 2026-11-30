"""Paired research capture uses real local Git and an offline synthetic runner."""
import gzip
import hashlib
import importlib.util
import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('refill_runtime_fixture', HERE / 'acceptance_runtime.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)
HARNESS = 'macro-backtest/refill_dual/runner.py'
SCENARIOS = ['OLD_RETAINED_FINANCIAL_INPUTS', 'OLD_NEUTRAL_NONCHART', 'NEW_V171_NEUTRAL_NONCHART',
             'NEW_V171_STRICT_EVIDENCE', 'NEW_V171_PIVOT_005', 'NEW_V171_PIVOT_020']
CODE_FILES = ['macro-backtest/backtest.py', 'macro-backtest/performance_metrics.py',
              'macro-backtest/refill_dual/__init__.py', 'macro-backtest/refill_dual/charts.py',
              'macro-backtest/refill_dual/engine.py', 'macro-backtest/refill_dual/policy.py', HARNESS]

RUNNER = '''import argparse, hashlib, json, pathlib, subprocess
def main():
 p=argparse.ArgumentParser();p.add_argument('--data-dir',required=True);p.add_argument('--output',required=True);p.add_argument('--as-of',required=True);a=p.parse_args()
 data=pathlib.Path(a.data_dir);options=json.loads((data/'fixture-options.json').read_text())
 sources=sorted(data.glob('*'))+[pathlib.Path('macro-backtest/refill_dual/current22.json')]
 inputs=[{'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'size_bytes':p.stat().st_size,'role':'synthetic'} for p in sources]
 config={'requested_start':'2026-06-30','as_of':a.as_of,'cash_target':0.01}
 targets=json.loads(sources[-1].read_text())['targets']
 rows=[]
 for s in options['scenarios']:
  old=s.startswith('OLD_');engine='LEGACY_ENGINE_PROXY_50_30_20' if old else 'REFILL_V1_7_1'
  cfg=dict(config,prominence=.005 if s.endswith('_005') else .02 if s.endswith('_020') else .01)
  if old: cfg.update(engine_policy=engine,financial_input_mode='RETAINED_REPORTED_QUARTERS_WITH_UNVERIFIED_PUBLICATION_DATES' if s=='OLD_RETAINED_FINANCIAL_INPUTS' else 'NEUTRAL_NONCHART')
  else: cfg['evidence_mode']='strict' if s=='NEW_V171_STRICT_EVIDENCE' else 'model'
  rows.append({'scenario_id':s,'engine':engine,'performance':options['performance'],'config':cfg,'targets':targets,'inputs':inputs,'execution_status':'EXECUTED','acceptance_status':'MODELED_MECHANICS','faithful_policy_acceptance':False})
 code_paths=['macro-backtest/backtest.py','macro-backtest/performance_metrics.py','macro-backtest/refill_dual/__init__.py','macro-backtest/refill_dual/charts.py','macro-backtest/refill_dual/engine.py','macro-backtest/refill_dual/policy.py','macro-backtest/refill_dual/runner.py']
 code={'commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'files':[{'path':p,'sha256':hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()} for p in code_paths]}
 for row in rows: row['code_identity']=code
 if options.get('single_code_file'): code['files']=code['files'][-1:]
 if options.get('extra_code_file'): code['files'].append({'path':'macro-backtest/refill_dual/current22.json','sha256':hashlib.sha256(sources[-1].read_bytes()).hexdigest()})
 if options.get('wrong_code_sha'): rows[0]['code_identity']['files'][0]['sha256']='0'*64
 if options.get('omit_input'): rows[0]['inputs']=[x for x in inputs if not x['path'].endswith('daily.csv.gz')]
 if options.get('omit_earnings'): rows[0]['inputs']=[x for x in inputs if not x['path'].endswith('earnings.csv')]
 if options.get('omit_provenance'): rows[0]['inputs']=[x for x in inputs if not x['path'].endswith('provenance.json')]
 if options.get('bad_input_hash'): rows[0]['inputs'][0]['sha256']='0'*64
 if options.get('faithful_claim'): rows[0]['faithful_policy_acceptance']=True
 if options.get('rewrite_input'): (data/'earnings.csv').write_text('changed after execution')
 if options.get('wrong_targets'): rows[0]['targets']={'AAA':0.99}
 if options.get('missing_execution'): rows[0]['execution_status']='NOT_RUN'
 if options.get('duplicate_scenario'): rows.append(rows[0])
 if options.get('wrong_engine'): rows[0]['engine']='SYNTHETIC_ENGINE'
 if options.get('wrong_financial_mode'): rows[0]['config']['financial_input_mode']='NEUTRAL_NONCHART'
 if options.get('wrong_evidence_mode'): next(row for row in rows if row['scenario_id']=='NEW_V171_STRICT_EVIDENCE')['config']['evidence_mode']='model'
 if options.get('wrong_pivot_mode'): next(row for row in rows if row['scenario_id']=='NEW_V171_PIVOT_005')['config']['prominence']=.01
 out=pathlib.Path(a.output);out.mkdir(parents=True,exist_ok=True)
 for i,row in enumerate(rows):
  detail=json.loads(json.dumps(row));detail.update(trades=[],ledger=[],decisions=[])
  row['trade_count']=0;row['result_path']=row['scenario_id']+'/result.json'
  if options.get('result_path_escape') and i==0: row['result_path']='../outside.json'
  if options.get('missing_detail') and i==0: continue
  if options.get('mismatched_detail') and i==0: detail['performance']['metrics']['ending_value']+=1
  path=out/row['scenario_id']/'result.json';path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(detail))
 result={'execution_status':'EXECUTED','study_type':'MODELED_MECHANICS_COMPARISON','full_policy_historical_acceptance':False,'scenarios':rows,'inputs':inputs,'code_identity':code,'old_core_sha256':hashlib.sha256(pathlib.Path('macro-backtest/backtest.py').read_bytes()).hexdigest()}
 manifest={'inputs':json.loads(json.dumps(inputs)),'code':json.loads(json.dumps(code)),'runtime':{'scope':'synthetic'}}
 if options.get('top_policy_claim'): result['full_policy_historical_acceptance']=True
 if options.get('wrong_study_type'): result['study_type']='HISTORICAL_POLICY'
 if options.get('top_omits_earnings'): result['inputs']=[x for x in inputs if not x['path'].endswith('earnings.csv')]
 if options.get('manifest_omits_earnings'): manifest['inputs']=[x for x in manifest['inputs'] if not x['path'].endswith('earnings.csv')]
 if options.get('manifest_wrong_code'): manifest['code']['files'][0]['sha256']='0'*64
 (out/'comparison.json').write_text(json.dumps(result))
 (out/'input_manifest.json').write_text(json.dumps(manifest))
 (out/'ledger.csv').write_text('date,scenario,action\\n2026-07-31,SYNTHETIC,NO_TRADE\\n')
if __name__=='__main__':main()
'''


class PairedCapture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.temp.name)
        self.data = self.root / 'macro-backtest/refill_dual/data'
        self.data.mkdir(parents=True)
        self.g('init', '-q')
        self.g('config', 'user.name', 'Fixture')
        self.g('config', 'user.email', 'fixture@example.invalid')
        (self.root / HARNESS).write_text(RUNNER)
        for filename in CODE_FILES:
            if filename != HARNESS:
                (self.root / filename).write_text('# Synthetic public source identity fixture only.\n')
        (self.data.parent / 'current22.json').write_text(json.dumps({'targets': {'AAA': .49, 'BBB': .50}, 'cash_target': .01}))
        bars = 'ticker,date,open,high,low,close,volume\n' + ''.join(
            f'{t},{d},10,10,10,10,100\n' for t in ['AAA', 'BBB']
            for d in ['2026-06-30', '2026-07-31', '2026-08-31', '2026-09-30'])
        (self.data / 'daily.csv.gz').write_bytes(gzip.compress(bars.encode(), mtime=0))
        (self.data / 'earnings.csv').write_text('ticker,date,epsActual\nAAA,2026-06-30,1.0\n')
        (self.data / 'provenance.json').write_text(json.dumps({'scope': 'SYNTHETIC PUBLIC FIXTURE',
             'daily_source': {'retrieved_utc': '2026-11-29T14:00:00Z'}}))
        (self.data / 'README.md').write_text('Synthetic public market-data fixture.\n')
        metric_spec = importlib.util.spec_from_file_location('refill_metric_fixture', HERE.parent / 'performance_metrics.py')
        metrics = importlib.util.module_from_spec(metric_spec)
        metric_spec.loader.exec_module(metrics)
        nav = metrics.UnitizedPerformance(100, '2026-06-30')
        nav.initial(100)
        for date, value in [('2026-07-31', 110), ('2026-08-31', 99), ('2026-09-30', 108.9)]:
            nav.observe(date, value)
        self.options = {'performance': nav.result('2026-11-30'), 'scenarios': SCENARIOS}
        self.commit_inputs()
        self.output = self.root / 'macro-backtest/results-refill-dual'
        self.bundle = self.root / 'macro-backtest/results-provenance/123-1/defense'

    def tearDown(self):
        self.temp.cleanup()

    def g(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True, stderr=subprocess.DEVNULL).strip()

    def commit_inputs(self):
        (self.data / 'fixture-options.json').write_text(json.dumps(self.options))
        self.g('add', '.')
        self.g('commit', '-qm', 'synthetic reviewed fixture')
        self.code = self.g('rev-parse', 'HEAD')

    def capture(self):
        env = {'GITHUB_REPOSITORY': runtime.REPOSITORY, 'GITHUB_REF_NAME': 'macro-backtest-v08',
               'GITHUB_SHA': self.code, 'GITHUB_RUN_ID': '123', 'GITHUB_RUN_ATTEMPT': '1'}
        args = ['--data-dir', 'macro-backtest/refill_dual/data', '--output', 'macro-backtest/results-refill-dual',
                '--as-of', '2026-11-30T18:00:00Z']
        try:
            capture = runtime.Capture(self.root, self.bundle, HARNESS, args, env)
        except ValueError as exc:
            if 'unsupported harness' in str(exc):
                self.fail('Paired offline runner cannot enter the captured acceptance route: ' + str(exc))
            raise
        capture.run(self.output)
        return capture

    def provider(self):
        return {'id': 123, 'run_attempt': 1, 'repository': {'full_name': runtime.REPOSITORY},
                'path': '.github/workflows/macro-defense-mix-test.yml', 'head_sha': self.code,
                'head_branch': 'macro-backtest-v08', 'status': 'completed', 'conclusion': 'success',
                'html_url': f'https://github.com/{runtime.REPOSITORY}/actions/runs/123'}

    def persist_and_accept(self):
        self.g('add', '.')
        self.g('commit', '-qm', 'captured synthetic paired result')
        result_commit = self.g('rev-parse', 'HEAD')
        records = runtime.prepare_common(self.bundle, result_commit, self.root / 'acceptance-records')
        accepted = runtime.verify_bundle(self.bundle, self.provider(), records, HERE, result_commit)
        return accepted, [json.loads(pathlib.Path(p).read_text()) for p in records]

    def test_paired_execution_preserves_bytes_and_accepts_only_modeled_mechanics(self):
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.data.glob('*')}
        self.capture()
        self.assertEqual(before, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.data.glob('*')})
        accepted, records = self.persist_and_accept()
        self.assertEqual(accepted['status'], 'ACCEPTED')
        self.assertEqual(accepted['acceptance_scope'], 'MODELED_MECHANICS')
        self.assertIs(accepted['faithful_policy_acceptance'], False)
        self.assertEqual([x['scenario_id'] for x in records], SCENARIOS)
        for record in records:
            self.assertIn('MODELED_MECHANICS', record['identity']['information_set'])
            self.assertEqual(record['historical_evidence']['status'], 'NOT_APPLICABLE')
            self.assertEqual(record['data_coverage'][0]['months'][-1]['last_observation'], '2026-09-30')

    def rejection_case(self, option, expected):
        self.options[option] = True
        self.commit_inputs()
        with self.assertRaisesRegex(ValueError, expected):
            self.capture()

    def test_full_policy_authority_claim_is_rejected(self):
        self.rejection_case('faithful_claim', 'modeled mechanics')

    def test_reported_input_hash_must_match_captured_source(self):
        self.rejection_case('bad_input_hash', 'consumed input')

    def test_daily_price_input_cannot_be_omitted(self):
        self.rejection_case('omit_input', 'daily.*input')

    def test_scenario_targets_cannot_drop_a_seat(self):
        self.rejection_case('wrong_targets', 'targets')

    def test_not_executed_scenario_is_not_a_complete_run(self):
        self.rejection_case('missing_execution', 'executed')

    def test_duplicate_scenario_cannot_masquerade_as_two_results(self):
        self.rejection_case('duplicate_scenario', 'duplicate')

    def test_comparison_requires_old_new_and_strict_scenarios(self):
        self.options['scenarios'] = SCENARIOS[:2]
        self.commit_inputs()
        with self.assertRaisesRegex(ValueError, 'required.*scenarios'):
            self.capture()

    def test_input_rewritten_by_runner_is_rejected(self):
        self.rejection_case('rewrite_input', 'source commit')

    def test_gate_rejects_claim_escalation_even_with_resealed_raw_output(self):
        self.capture()
        raw = self.bundle / 'output/comparison.json'
        value = json.loads(raw.read_text())
        value['scenarios'][0]['faithful_policy_acceptance'] = True
        raw.write_text(json.dumps(value))
        manifest_path = self.bundle / 'capture-manifest.json'
        manifest = json.loads(manifest_path.read_text())
        for item in manifest['outputs']:
            if item['path'] == 'output/comparison.json':
                item['sha256'] = hashlib.sha256(raw.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'modeled mechanics'):
            self.persist_and_accept()

    def add_october_endpoint(self, observed_date):
        bars = gzip.decompress((self.data / 'daily.csv.gz').read_bytes()).decode()
        bars += ''.join(f'{ticker},2026-10-30,10,10,10,10,100\n' for ticker in ['AAA', 'BBB'])
        (self.data / 'daily.csv.gz').write_bytes(gzip.compress(bars.encode(), mtime=0))
        metric_spec = importlib.util.spec_from_file_location('refill_endpoint_metrics', HERE.parent / 'performance_metrics.py')
        metrics = importlib.util.module_from_spec(metric_spec)
        metric_spec.loader.exec_module(metrics)
        nav = metrics.UnitizedPerformance(100, '2026-06-30')
        nav.initial(100)
        for date, value in [('2026-07-31', 110), ('2026-08-31', 99), ('2026-09-30', 108.9), (observed_date, 108.9)]:
            nav.observe(date, value)
        self.options['performance'] = nav.result('2026-11-30')
        self.commit_inputs()

    def test_actual_end_is_last_session_while_return_label_is_calendar_end(self):
        self.add_october_endpoint('2026-10-30')
        self.capture()
        _, records = self.persist_and_accept()
        for record in records:
            self.assertEqual(record['actual_end'], '2026-10-30')
            self.assertEqual(record['return_month_ends'][-1], '2026-10-31')
            self.assertEqual(record['performance']['final_observation_date'], '2026-10-30')

    def test_calendar_label_cannot_be_substituted_for_actual_observation(self):
        self.add_october_endpoint('2026-10-31')
        with self.assertRaisesRegex(ValueError, 'actual.*observation'):
            self.capture()

    def test_reported_code_identity_must_match_executed_source(self):
        self.rejection_case('wrong_code_sha', 'code identity')

    def test_completed_observer_keeps_modeled_scope(self):
        self.capture()
        self.persist_and_accept()
        result_commit = self.g('rev-parse', 'HEAD')
        job = self.root / 'observer-job'
        artifact_folder = job / 'captured'
        artifact_folder.mkdir(parents=True)
        shutil.copytree(self.bundle, artifact_folder / 'bundle')
        (artifact_folder / 'seal.json').write_text(json.dumps({'result_commit': result_commit,
            'bundle_path': self.bundle.relative_to(self.root).as_posix(), 'kind': 'defense'}))
        run = {**self.provider(), 'head_repository': {'full_name': runtime.REPOSITORY}, 'event': 'workflow_dispatch',
               'workflow_id': 369746177, 'name': 'MACRO Defense Mix Test'}
        artifact = {'id': 321, 'name': 'macro-capture-123-1', 'expired': False,
                    'workflow_run': {'id': 123, 'head_sha': self.code}}
        (job / 'provider-run.json').write_text(json.dumps(run))
        (job / 'artifact.json').write_text(json.dumps(artifact))
        self.g('checkout', '-q', '--detach', self.code)
        check_spec = importlib.util.spec_from_file_location('paired_persisted_fixture', HERE / 'verify_persisted_capture.py')
        check = importlib.util.module_from_spec(check_spec)
        check_spec.loader.exec_module(check)
        proof = check.verify(self.root, artifact_folder, run, artifact)
        (job / 'proof.json').write_text(json.dumps(proof))
        observer_spec = importlib.util.spec_from_file_location('paired_observer_fixture', HERE / 'accept_observed_capture.py')
        observer = importlib.util.module_from_spec(observer_spec)
        observer_spec.loader.exec_module(observer)
        result = observer.evaluate(self.root, artifact_folder, job / 'provider-run.json', job / 'proof.json', job / 'gate-result.json')
        self.assertEqual(result, 0)
        gate = json.loads((job / 'gate-result.json').read_text())
        self.assertTrue(gate['scope'].startswith('MODELED_MECHANICS'))
        self.assertIs(gate['faithful_policy_acceptance'], False)
        self.assertEqual(len(list((job / 'acceptance-records').glob('result-*.json'))), 6)

    def test_production_capture_rejects_only_three_generic_runner_arms(self):
        self.options['scenarios'] = ['OLD_NEUTRAL_NONCHART', 'NEW_V171_NEUTRAL_NONCHART', 'NEW_V171_STRICT_EVIDENCE']
        self.commit_inputs()
        with self.assertRaisesRegex(ValueError, 'required.*scenarios'):
            self.capture()

    def test_production_capture_requires_retained_financial_reference(self):
        self.options['scenarios'] = SCENARIOS[1:]
        self.commit_inputs()
        with self.assertRaisesRegex(ValueError, 'required.*scenarios'):
            self.capture()

    def test_production_capture_requires_both_sensitivities(self):
        self.options['scenarios'] = SCENARIOS[:-1]
        self.commit_inputs()
        with self.assertRaisesRegex(ValueError, 'required.*scenarios'):
            self.capture()

    def test_single_correct_source_hash_is_not_complete_code_identity(self):
        self.rejection_case('single_code_file', 'code identity.*set')

    def test_unreviewed_extra_source_identity_is_rejected(self):
        self.rejection_case('extra_code_file', 'code identity.*set')

    def test_retained_earnings_input_cannot_be_omitted(self):
        self.rejection_case('omit_earnings', 'complete committed input')

    def test_committed_provenance_input_cannot_be_omitted(self):
        self.rejection_case('omit_provenance', 'complete committed input')

    def test_top_level_policy_claim_is_rejected(self):
        self.rejection_case('top_policy_claim', 'top-level.*policy')

    def test_top_level_study_type_must_match_modeled_mechanics(self):
        self.rejection_case('wrong_study_type', 'study type')

    def test_top_level_inputs_must_include_full_committed_set(self):
        self.rejection_case('top_omits_earnings', 'complete committed input')

    def test_output_manifest_cannot_omit_consumed_earnings(self):
        self.rejection_case('manifest_omits_earnings', 'input manifest')

    def test_output_manifest_code_hashes_must_match_comparison(self):
        self.rejection_case('manifest_wrong_code', 'input manifest')

    def test_gate_rechecks_resealed_top_level_policy_claim(self):
        self.capture()
        raw = self.bundle / 'output/comparison.json'
        value = json.loads(raw.read_text())
        value['full_policy_historical_acceptance'] = True
        raw.write_text(json.dumps(value))
        manifest_path = self.bundle / 'capture-manifest.json'
        manifest = json.loads(manifest_path.read_text())
        for item in manifest['outputs']:
            if item['path'] == 'output/comparison.json':
                item['sha256'] = hashlib.sha256(raw.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'top-level.*policy'):
            self.persist_and_accept()

    def test_expected_engine_identity_is_required_for_each_arm(self):
        self.rejection_case('wrong_engine', 'engine identity')

    def test_retained_reference_cannot_be_labeled_as_neutral_financial_mode(self):
        self.rejection_case('wrong_financial_mode', 'scenario mode')

    def test_strict_diagnostic_cannot_be_run_in_model_mode(self):
        self.rejection_case('wrong_evidence_mode', 'scenario mode')

    def test_sensitivity_identity_requires_its_declared_pivot_setting(self):
        self.rejection_case('wrong_pivot_mode', 'scenario mode')

    def test_each_summary_requires_a_retained_detailed_result(self):
        self.rejection_case('missing_detail', 'detailed scenario result')

    def test_detailed_performance_must_match_comparison_summary(self):
        self.rejection_case('mismatched_detail', 'detailed scenario result')

    def test_summary_cannot_redirect_detailed_result_path(self):
        self.rejection_case('result_path_escape', 'scenario result path')

    def test_price_retrieval_timestamp_is_preserved_separately_from_capture_time(self):
        self.capture()
        _, records = self.persist_and_accept()
        for record in records:
            self.assertEqual(record['data_coverage'][0]['retrieved_at'], '2026-11-29T14:00:00Z')
        manifest = json.loads((self.bundle / 'capture-manifest.json').read_text())
        index = json.loads((self.bundle / manifest['refill_research']['input_set']['path']).read_text())
        self.assertEqual(index['price_provider_retrieved_at'], '2026-11-29T14:00:00Z')
        self.assertNotEqual(index['captured_at'], index['price_provider_retrieved_at'])

    def test_observer_rechecks_resealed_detailed_result(self):
        self.capture()
        raw = self.bundle / 'output' / SCENARIOS[0] / 'result.json'
        value = json.loads(raw.read_text())
        value['performance']['metrics']['ending_value'] += 1
        raw.write_text(json.dumps(value))
        manifest_path = self.bundle / 'capture-manifest.json'
        manifest = json.loads(manifest_path.read_text())
        for item in manifest['outputs']:
            if item['path'] == raw.relative_to(self.bundle).as_posix():
                item['sha256'] = hashlib.sha256(raw.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'detailed scenario result'):
            self.persist_and_accept()


if __name__ == '__main__':
    unittest.main(verbosity=2)
