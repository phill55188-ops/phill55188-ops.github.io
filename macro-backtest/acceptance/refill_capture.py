"""Capture reviewed offline paired inputs; never grant historical policy acceptance."""
import argparse
import datetime as dt
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

HARNESS = 'macro-backtest/refill_dual/runner.py'
DATA_DIR = 'macro-backtest/refill_dual/data'
TARGETS = 'macro-backtest/refill_dual/current22.json'
INFORMATION_SET = ('MODELED_MECHANICS: reviewed retrospective public inputs; strict evidence mode is a '
                   'missing-evidence diagnostic. Full historical policy acceptance is false.')
REQUIRED_SCENARIOS = {'OLD_RETAINED_FINANCIAL_INPUTS', 'OLD_NEUTRAL_NONCHART', 'NEW_V171_NEUTRAL_NONCHART',
                      'NEW_V171_STRICT_EVIDENCE', 'NEW_V171_PIVOT_005', 'NEW_V171_PIVOT_020'}
CODE_FILES = {'macro-backtest/backtest.py', 'macro-backtest/performance_metrics.py',
              'macro-backtest/refill_dual/__init__.py', 'macro-backtest/refill_dual/charts.py',
              'macro-backtest/refill_dual/engine.py', 'macro-backtest/refill_dual/policy.py', HARNESS}
REQUIRED_INPUTS = {TARGETS, *(DATA_DIR + '/' + name for name in ['daily.csv.gz', 'earnings.csv', 'provenance.json', 'README.md'])}
SCENARIO_MODES = {
    'OLD_RETAINED_FINANCIAL_INPUTS': ('LEGACY_ENGINE_PROXY_50_30_20', {'engine_policy': 'LEGACY_ENGINE_PROXY_50_30_20', 'financial_input_mode': 'RETAINED_REPORTED_QUARTERS_WITH_UNVERIFIED_PUBLICATION_DATES', 'prominence': .01}),
    'OLD_NEUTRAL_NONCHART': ('LEGACY_ENGINE_PROXY_50_30_20', {'engine_policy': 'LEGACY_ENGINE_PROXY_50_30_20', 'financial_input_mode': 'NEUTRAL_NONCHART', 'prominence': .01}),
    'NEW_V171_NEUTRAL_NONCHART': ('REFILL_V1_7_1', {'evidence_mode': 'model', 'prominence': .01}),
    'NEW_V171_STRICT_EVIDENCE': ('REFILL_V1_7_1', {'evidence_mode': 'strict', 'prominence': .01}),
    'NEW_V171_PIVOT_005': ('REFILL_V1_7_1', {'evidence_mode': 'model', 'prominence': .005}),
    'NEW_V171_PIVOT_020': ('REFILL_V1_7_1', {'evidence_mode': 'model', 'prominence': .02}),
}


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    def reject(value):
        raise ValueError('nonfinite research JSON: ' + value)
    return json.loads(Path(path).read_text(), parse_constant=reject)


def source_path(root, relative):
    path = Path(relative)
    require(not path.is_absolute() and '..' not in path.parts, 'unsafe research input path')
    current = root
    for part in path.parts:
        current = current / part
        require(not current.is_symlink(), 'research input symlink prohibited')
    require(current.resolve().is_relative_to(root), 'research input outside checkout')
    return current


def source_bytes(root, commit, relative):
    path = source_path(root, relative)
    data = path.read_bytes()
    tracked = subprocess.check_output(['git', '-C', str(root), 'show', commit + ':' + relative])
    require(data == tracked, 'research input differs from executed source commit: ' + relative)
    return data


def committed_input_paths(root, code_commit):
    listed = subprocess.check_output(['git', '-C', str(root), 'ls-tree', '-r', '--name-only', '-z',
                                      code_commit, '--', DATA_DIR, TARGETS]).decode().split('\0')
    paths = sorted(path for path in listed if path)
    require(REQUIRED_INPUTS <= set(paths), 'complete committed input set requires prices, earnings, provenance and targets')
    return paths


def validate_input_set(consumed, sources):
    require(isinstance(consumed, list) and consumed, 'paired consumed input identities missing')
    paths = [item.get('path') for item in consumed]
    require(len(paths) == len(set(paths)), 'duplicate consumed input')
    require(DATA_DIR + '/daily.csv.gz' in paths, 'daily price input missing')
    by_path = {item['path']: item for item in sources}
    require(set(paths) == set(by_path), 'complete committed input set must be declared without omissions or extras')
    for item in consumed:
        expected = by_path[item['path']]
        require(item.get('sha256') == expected['sha256'] and item.get('size_bytes') == expected['size_bytes'],
                'consumed input differs from captured source: ' + item['path'])


def validate_code_identity(identity, root, code_commit):
    require(isinstance(identity, dict) and identity.get('commit') == code_commit and identity.get('files'),
            'paired code identity is missing or names another commit')
    code_paths = [item['path'] for item in identity['files']]
    require(len(code_paths) == len(set(code_paths)), 'duplicate paired code identity')
    require(set(code_paths) == CODE_FILES, 'paired code identity must contain the exact reviewed source set')
    for item in identity['files']:
        original = source_bytes(root, code_commit, item['path'])
        require(sha(original) == item['sha256'], 'paired code identity differs from executed source')


def validate_comparison(result, input_manifest, targets, sources, as_of, root, code_commit):
    require(result.get('study_type') == 'MODELED_MECHANICS_COMPARISON', 'paired study type must be modeled mechanics')
    require(result.get('full_policy_historical_acceptance') is False, 'top-level full historical policy acceptance must be false')
    require(result.get('execution_status') == 'EXECUTED', 'paired study was not executed')
    validate_input_set(result.get('inputs'), sources)
    validate_code_identity(result.get('code_identity'), root, code_commit)
    require(result.get('old_core_sha256') == sha(source_bytes(root, code_commit, 'macro-backtest/backtest.py')),
            'top-level old core identity differs from executed source')
    require(input_manifest.get('inputs') == result['inputs'] and input_manifest.get('code') == result['code_identity'],
            'output input manifest differs from complete comparison identity')
    scenarios = result.get('scenarios')
    require(isinstance(scenarios, list) and scenarios, 'paired scenarios missing')
    names = [row.get('scenario_id') for row in scenarios]
    require(len(names) == len(set(names)), 'duplicate paired scenario')
    require(set(names) == REQUIRED_SCENARIOS, 'required production paired scenarios must be the exact six reviewed arms')
    for row in scenarios:
        engine, mode = SCENARIO_MODES[row['scenario_id']]
        require(row.get('engine') == engine, 'paired engine identity does not match the reviewed scenario')
        require(row.get('code_identity') == result['code_identity'], 'scenario code identity differs from complete comparison identity')
        require(row.get('execution_status') == 'EXECUTED', 'paired scenario was not executed')
        require(row.get('acceptance_status') == 'MODELED_MECHANICS' and row.get('faithful_policy_acceptance') is False,
                'paired scenario must remain modeled mechanics only')
        require(row.get('targets') == targets['targets'], 'paired targets differ from reviewed model seats')
        config = row.get('config', {})
        require(all(config.get(key) == value for key, value in mode.items()), 'paired scenario mode does not match the reviewed arm')
        require(config.get('cash_target') == targets['cash_target'], 'paired cash target differs from reviewed model')
        require(dt.datetime.fromisoformat(config['as_of'].replace('Z', '+00:00')) == as_of, 'paired as-of differs from invoked CLI')
        dt.date.fromisoformat(config['requested_start'])
        validate_input_set(row.get('inputs'), sources)
        require(row['inputs'] == result['inputs'], 'scenario consumed input manifest differs from complete comparison identity')


def validate_details(result, output, captured_paths=None, started=None):
    for row in result['scenarios']:
        relative = row['scenario_id'] + '/result.json'
        require(row.get('result_path') == relative, 'detailed scenario result path does not match its identity')
        if captured_paths is not None:
            require('output/' + relative in captured_paths, 'detailed scenario result is not retained in captured outputs')
        path = source_path(output, relative)
        require(path.is_file(), 'detailed scenario result is missing')
        if started is not None:
            require(path.stat().st_mtime_ns >= started, 'detailed scenario result was not freshly generated')
        detail = read_json(path)
        require(isinstance(detail.get('trades'), list), 'detailed scenario result has no trade ledger')
        if row['engine'] == 'REFILL_V1_7_1':
            require(isinstance(detail.get('ledger'), list) and isinstance(detail.get('decisions'), list),
                    'detailed scenario result has no allocation or decision ledger')
        expected = {key: value for key, value in detail.items() if key not in ('ledger', 'trades', 'decisions')}
        expected['trade_count'] = detail.get('trade_count', len(detail['trades']))
        expected['result_path'] = relative
        require(row == expected, 'detailed scenario result differs from its complete comparison summary')


def price_retrieved_at(provenance):
    value = provenance.get('daily_source', {}).get('retrieved_utc')
    require(isinstance(value, str) and value, 'price provider retrieval timestamp missing from provenance')
    parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(parsed.tzinfo is not None, 'price provider retrieval timestamp must include a timezone')
    return value


def price_frame(data):
    import pandas as pd
    daily = pd.read_csv(io.BytesIO(data), compression='gzip')
    daily['date'] = pd.to_datetime(daily['date'])
    wide = daily.pivot(index='date', columns='ticker', values='close').sort_index()
    wide.columns = pd.MultiIndex.from_tuples([(ticker, 'Close') for ticker in wide.columns])
    return wide


def verify_sources(root, bundle, manifest, coverage_function):
    """Rebind captured bytes to the original code tree, not only the result tree."""
    research = manifest.get('refill_research', {})
    require(research.get('claim') == 'MODELED_MECHANICS' and research.get('faithful_policy_acceptance') is False,
            'paired capture must remain modeled mechanics only')
    require(research.get('information_set') == INFORMATION_SET, 'paired information set changed')
    item = research['input_set']
    index_path = source_path(bundle, item['path'])
    require(sha(index_path.read_bytes()) == item['sha256'], 'paired input index hash mismatch')
    index = read_json(index_path)
    require(index['code_commit'] == manifest['execution']['code_commit'], 'paired input source commit mismatch')
    require(index.get('sources'), 'paired input set is empty')
    source_paths = [source['path'] for source in index['sources']]
    require(len(source_paths) == len(set(source_paths)) and sorted(source_paths) == committed_input_paths(root, index['code_commit']),
            'complete committed input set is not retained in capture')
    for source in index['sources']:
        retained = source_path(bundle, source['captured']['path']).read_bytes()
        require(sha(retained) == source['sha256'] == source['captured']['sha256'], 'paired retained input changed')
        original = subprocess.check_output(['git', '-C', str(root), 'show', index['code_commit'] + ':' + source['path']])
        require(retained == original and len(retained) == source['size_bytes'], 'paired input not bound to source tree')
    outputs = [x for x in manifest['outputs'] if x['path'] == 'output/comparison.json']
    require(len(outputs) == 1, 'paired comparison output missing or ambiguous')
    result = read_json(source_path(bundle, outputs[0]['path']))
    input_outputs = [x for x in manifest['outputs'] if x['path'] == 'output/input_manifest.json']
    require(len(input_outputs) == 1, 'paired input manifest output missing or ambiguous')
    input_manifest = read_json(source_path(bundle, input_outputs[0]['path']))
    target_source = next(x for x in index['sources'] if x['path'] == TARGETS)
    targets = read_json(source_path(bundle, target_source['captured']['path']))
    validate_comparison(result, input_manifest, targets, index['sources'],
                        dt.datetime.fromisoformat(index['as_of'].replace('Z', '+00:00')), root, index['code_commit'])
    validate_details(result, bundle / 'output', {item['path'] for item in manifest['outputs']})
    scenarios = result['scenarios']
    require(sorted(row['scenario_id'] for row in scenarios) == sorted(call['scenario_id'] for call in manifest['calls']),
            'paired result and captured scenario coverage differ')
    daily_source = next(x for x in index['sources'] if x['path'] == DATA_DIR + '/daily.csv.gz')
    provenance_source = next(x for x in index['sources'] if x['path'] == DATA_DIR + '/provenance.json')
    retrieved = price_retrieved_at(read_json(source_path(bundle, provenance_source['captured']['path'])))
    require(index.get('price_provider_retrieved_at') == retrieved, 'retained provider retrieval time differs from provenance')
    captured_at = dt.datetime.fromisoformat(index['captured_at'].replace('Z', '+00:00'))
    require(captured_at.tzinfo is not None and dt.datetime.fromisoformat(retrieved.replace('Z', '+00:00')) <= captured_at <= dt.datetime.fromisoformat(manifest['finished_at']),
            'provider retrieval and capture timestamps are inconsistent')
    wide = price_frame(source_path(bundle, daily_source['captured']['path']).read_bytes())
    by_name = {row['scenario_id']: row for row in scenarios}
    for call in manifest['calls']:
        scenario = by_name[call['scenario_id']]
        performance = scenario['performance']
        months = [row['month_end'] for row in performance['monthly_returns']]
        declared = call['data_coverage'][0]
        require(declared['retrieved_at'] == retrieved, 'price coverage retrieval differs from provider provenance')
        coverage = coverage_function(wide, list(scenario['targets']), months, retrieved, item['path'])
        require(call['data_coverage'] == [coverage], 'paired coverage differs from retained daily observations')
        actual_end = coverage['months'][-1]['last_observation']
        require(call.get('actual_end') == actual_end == performance['final_observation_date'],
                'paired actual end differs from retained observation')
    return index


def run(capture, output, coverage_function):
    """Execute the explicit CLI once, with all consumed retained inputs captured."""
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument('--data-dir', required=True)
        parser.add_argument('--output', required=True)
        parser.add_argument('--as-of', required=True)
        args = parser.parse_args(capture.manifest['argv'])
        require(args.data_dir == DATA_DIR, 'paired capture requires the reviewed public data directory')
        root = capture.root
        output = Path(output).resolve()
        require(source_path(root, args.output).resolve() == output, 'paired output argument mismatch')
        as_of = dt.datetime.fromisoformat(args.as_of.replace('Z', '+00:00'))
        require(as_of.tzinfo is not None, 'paired as-of must include a timezone')
        data_dir = source_path(root, DATA_DIR)
        sources = committed_input_paths(root, capture.manifest['execution']['code_commit'])
        actual_sources = sorted([p.relative_to(root).as_posix() for p in data_dir.rglob('*') if p.is_file()] + [TARGETS])
        require(actual_sources == sources, 'complete committed input set differs from files available to the runner')
        inputs = []
        for i, relative in enumerate(sources):
            data = source_bytes(root, capture.manifest['execution']['code_commit'], relative)
            saved = capture.save_bytes(f'refill-input-{i:04d}.bin', data, 'reviewed-public-research-input', {'source_path': relative})
            inputs.append({'path': relative, 'sha256': sha(data), 'size_bytes': len(data), 'captured': saved})
        retrieved = price_retrieved_at(read_json(data_dir / 'provenance.json'))
        captured_at = dt.datetime.now(dt.timezone.utc)
        require(dt.datetime.fromisoformat(retrieved.replace('Z', '+00:00')) <= captured_at,
                'price provider retrieval occurs after input capture')
        index = {'code_commit': capture.manifest['execution']['code_commit'], 'sources': inputs, 'as_of': args.as_of,
                 'price_provider_retrieved_at': retrieved, 'captured_at': captured_at.isoformat(),
                 'scope': 'Committed public research inputs; provider retrieval and capture times are distinct and do not establish historical publication availability.'}
        input_set = capture.save_bytes('refill-input-set.json', (json.dumps(index, sort_keys=True) + '\n').encode(), 'paired-engine-input-set')
        capture.manifest['refill_research'] = {'claim': 'MODELED_MECHANICS', 'faithful_policy_acceptance': False,
                                             'information_set': INFORMATION_SET, 'input_set': input_set}
        subprocess.run([sys.executable, str(root / HARNESS), *capture.manifest['argv']], cwd=root, check=True)
        for source in inputs:
            require(sha(source_bytes(root, index['code_commit'], source['path'])) == source['sha256'],
                    'paired input changed during execution')
        comparison = source_path(root, args.output + '/comparison.json')
        require(comparison.stat().st_mtime_ns >= capture.started, 'paired comparison was not freshly generated')
        result = read_json(comparison)
        scenarios = result.get('scenarios')
        input_manifest = source_path(root, args.output + '/input_manifest.json')
        require(input_manifest.is_file() and input_manifest.stat().st_mtime_ns >= capture.started, 'paired input manifest was not freshly generated')
        validate_comparison(result, read_json(input_manifest), read_json(root / TARGETS), inputs, as_of, root, index['code_commit'])
        validate_details(result, output, started=capture.started)
        wide = price_frame((data_dir / 'daily.csv.gz').read_bytes())
        for scenario in scenarios:
            performance = scenario['performance']
            months = [row['month_end'] for row in performance['monthly_returns']]
            config = {'scenario_id': scenario['scenario_id'], 'test_type': 'COMMON_WINDOW_ARCHITECTURE',
                      'information_set': INFORMATION_SET, 'research_claim': 'MODELED_MECHANICS',
                      'faithful_policy_acceptance': False, 'engine': scenario['engine'],
                      'code_identity': scenario['code_identity'],
                      'runner_config': scenario['config'], 'targets': scenario['targets'],
                      'consumed_inputs': scenario['inputs']}
            captured_config = capture.config(config)
            coverage = coverage_function(wide, list(scenario['targets']), months, retrieved, input_set['path'])
            actual_end = coverage['months'][-1]['last_observation']
            require(performance['final_observation_date'] == actual_end, 'paired actual end must equal the final daily observation')
            capture.manifest['calls'].append({'scenario_id': scenario['scenario_id'], 'config': captured_config,
                                             'data': [input_set], 'actual_start': performance['inception_date'],
                                             'actual_end': actual_end,
                                             'requested_start': scenario['config']['requested_start'],
                                             'return_month_ends': months, 'data_coverage': [coverage],
                                             'test_type': 'COMMON_WINDOW_ARCHITECTURE'})
        capture.finish(output)
    except BaseException:
        capture.manifest['status'] = 'FAILED'
        capture.manifest['finished_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
        (capture.bundle / 'capture-manifest.json').write_text(json.dumps(capture.manifest, indent=2, sort_keys=True) + '\n')
        raise
