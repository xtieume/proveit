"""Exercise the real named-run contract gate with three isolated sample projects."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from contract_coverage import run_checker

SCRIPT = Path(__file__).with_name('goalrun.py')
EXAMPLE = SCRIPT.parents[4] / 'docs/examples/stock'


class ContractRunTests(unittest.TestCase):
    def test_checker_timeout_kills_child_that_keeps_pipes_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            parent = root / 'parent.py'
            child = ("import time; from pathlib import Path; "
                     "Path('started').touch(); time.sleep(1.25); Path('escaped').touch()")
            parent.write_text(
                'import subprocess, sys\n'
                f'subprocess.Popen([sys.executable, "-c", {child!r}])\n')
            with self.assertRaisesRegex(TimeoutError, 'checker exceeded'):
                run_checker([sys.executable, str(parent)], root, [], timeout=0.9)
            self.assertTrue((root / 'started').is_file(), 'child never started')
            time.sleep(1.3)
            self.assertFalse((root / 'escaped').exists(), 'checker child survived timeout')

    def test_named_contract_gate(self):
        for name, actions, limit in (
            ('stock', ['+1', '+2', '-1', '-2'], 2),
            ('door', ['+1', '-1'], 1),
            ('seat-capacity', ['+1', '-1'], 3),
        ):
            with self.subTest(project=name), tempfile.TemporaryDirectory(prefix=name) as tmp:
                self.exercise(Path(tmp), name, actions, limit)

    def exercise(self, root, name, actions, limit):
        def cli(*args, code=0):
            result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=root,
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
            return result.stdout + result.stderr

        spec = root / f'{name}.contract.json'
        # This path is outside the workspace fingerprint's normal source walk.
        adapter = root / '.testcases/adapter.py'
        adapter.parent.mkdir()
        adapter_path = str(adapter.relative_to(root))
        source = (EXAMPLE / 'check_stock.py').read_text().replace('<= 2', f'<= {limit}')
        adapter.write_text(source)
        contract = json.loads((EXAMPLE / 'stock.contract.json').read_text())
        if name != 'stock':
            contract['states'] = list(map(str, range(limit + 1)))
            contract['invariant']['allowed_states'] = contract['states']
            contract['actions'] = actions
            contract['depth'] = 4
            contract['precondition'] = f'Capacity {limit}.'
            contract['invariant']['statement'] = f'Count between zero and {limit}.'
            contract['transitions'] = {
                state: {action: {'next': str(min(limit, max(0, target))) if 0 <= target <= limit else state,
                                 'accept': 0 <= target <= limit}
                        for action in actions for target in [int(state) + int(action)]}
                for state in contract['states']
            }
            for obligation in contract['obligations']:
                obligation['trace'] = [action[0] + '1' for action in obligation['trace']]
        contract['checker'] = [sys.executable, adapter_path]

        def save():
            contract['checker_sha256'] = {adapter_path: hashlib.sha256(adapter.read_bytes()).hexdigest()}
            spec.write_text(json.dumps(contract))

        save()
        (root / 'feature.txt').write_text('old\n')
        cli('init', name, '--goal', name, '--spec', spec.name)
        token = json.loads(cli('resume', name, '--owner', 'sample'))['token']
        run = root / '.testcases/runs' / name / 'goalrun'
        (run / 'reqs.txt').write_text('REQ-A\n')
        (run / 'ledger.tsv').write_text(
            'REQ-A\tFeature ships\tpython3 -c "assert open(\'feature.txt\').read().strip() == \'old\'"'
            '\t-\tfeature.txt :: old :: broken\n')
        args = ('--run', name, '--token', token)

        missing = contract['obligations'].pop()
        save()
        self.assertIn('categories missing', cli(*args, '--lint-ledger', code=1))
        self.assertIn('NOT DONE', cli(*args, '--verify', code=1))
        contract['obligations'].append(missing)
        save()
        cli(*args, '--lint-ledger')
        result = cli(*args, '--verify')
        self.assertIn('PROVEN finite-model invariant', result)
        self.assertIn('DONE', result)
        if name == 'stock':
            self.assertIn('EXHAUSTIVE 84', result)

        broken = source.replace('held = candidate', 'held = candidate if len(observations) < 2 else held')
        adapter.write_text(broken)
        self.assertTrue(json.loads(cli('inspect', name))['proof_stale'])
        self.assertIn('checker changed', cli(*args, '--verify', code=1))
        save()
        self.assertIn('counterexample seed=', cli(*args, '--verify', code=1))
        state = json.loads(cli('inspect', name))
        self.assertTrue(state['proof_stale'])
        adapter.write_text(source)
        save()
        self.assertIn('DONE', cli(*args, '--verify'))


if __name__ == '__main__':
    unittest.main()
