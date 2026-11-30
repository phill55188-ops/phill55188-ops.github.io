"""Run the workflow's shell routing with an isolated command receipt boundary."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[2]


class RefillWorkflowRouting(unittest.TestCase):
    def run_capture_step(self, mode=None, as_of='2026-11-30T18:00:00Z'):
        workflow = yaml.load((ROOT / '.github/workflows/macro-defense-mix-test.yml').read_text(), Loader=yaml.BaseLoader)
        matches = [step for step in workflow['jobs']['defense-mix-test']['steps'] if step.get('id') == 'capture_generation']
        self.assertEqual(len(matches), 1, 'Workflow has no bounded legacy/paired capture routing')
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            executable = root / 'python'
            executable.write_text('#!' + sys.executable + '\nimport json,os,pathlib,sys\npathlib.Path(os.environ["COMMAND_RECEIPT"]).write_text(json.dumps(sys.argv[1:]))\n')
            executable.chmod(0o755)
            receipt = root / 'command.json'
            environment = dict(os.environ, PATH=str(root) + os.pathsep + os.environ['PATH'],
                               COMMAND_RECEIPT=str(receipt), GITHUB_RUN_ID='123', GITHUB_RUN_ATTEMPT='2',
                               RESEARCH_AS_OF=as_of)
            if mode is not None:
                environment['RESEARCH_MODE'] = mode
            else:
                environment.pop('RESEARCH_MODE', None)
            result = subprocess.run(['bash', '-e', '-c', matches[0]['run']], cwd=root, env=environment,
                                    capture_output=True, text=True)
            return result, json.loads(receipt.read_text()) if receipt.exists() else None

    def test_default_still_executes_original_defense_capture(self):
        result, command = self.run_capture_step()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(command[command.index('--harness') + 1], 'macro-backtest/defense_mix_test.py')
        self.assertEqual(command[command.index('--output') + 1], 'macro-backtest/results-defense-mix')

    def test_opt_in_routes_only_to_paired_capture_with_same_sealed_kind(self):
        result, command = self.run_capture_step('refill_dual')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(command[command.index('--harness') + 1], 'macro-backtest/refill_dual/runner.py')
        self.assertEqual(command[command.index('--bundle') + 1], 'macro-backtest/results-provenance/123-2/defense')
        self.assertEqual(command[command.index('--data-dir') + 1], 'macro-backtest/refill_dual/data')
        self.assertEqual(command[command.index('--as-of') + 1], '2026-11-30T18:00:00Z')

    def test_unknown_mode_exits_without_running_an_engine(self):
        result, command = self.run_capture_step('unreviewed')
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(command)


if __name__ == '__main__':
    unittest.main(verbosity=2)
