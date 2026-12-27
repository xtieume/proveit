"""Exercise the real named-run contract gate with three isolated sample projects."""

import fcntl
import hashlib
import os
import signal
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from contract_coverage import run_checker

SCRIPT = Path(__file__).with_name('goalrun.py')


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
        def cli(*args, code=0, stdin=None):
            result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=root,
                                    capture_output=True, text=True, timeout=20, input=stdin)
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
            return result.stdout + result.stderr

        generated = name != 'stock'
        spec = root / (f'{name}.md' if generated else f'{name}.contract.json')
        spec_source = f'# {name}\nOperations must keep held capacity within 0 and {limit}.\n'
        if generated:
            spec.write_text(spec_source)
        # This path is outside the workspace fingerprint's normal source walk.
        adapter = root / '.testcases/adapter.py'
        adapter.parent.mkdir()
        adapter_path = str(adapter.relative_to(root))
        source = f"""
import json
import sys


def observe(trace):
    held = 0
    observations = []
    for action in trace:
        candidate = held + int(action)
        accept = 0 <= candidate <= {limit}
        if accept:
            held = candidate
        observations.append({{'next': str(held), 'accept': accept}})
    return observations


json.dump([observe(trace) for trace in json.load(sys.stdin)], sys.stdout)
"""
        adapter.write_text(source)
        states = list(map(str, range(limit + 1)))
        transitions = {
            state: {
                action: {'next': str(target) if 0 <= target <= limit else state,
                         'accept': 0 <= target <= limit}
                for action in actions
                for target in [int(state) + int(action)]
            }
            for state in states
        }
        witnesses = {
            'partition': ('+1', '-1'), 'boundary': ('-1',),
            'combination': ('+1', '+1'), 'transition': ('+1',),
            'sequence': ('+1', '+1', '-1'), 'failure': ('-1', '-1'),
        }
        contract = {
            'version': '1', 'source': 'fixture definition', 'approved_by': 'test fixture',
            'assumptions': ['serial operations', 'fresh fixture per trace'],
            'precondition': f'Capacity is {limit}.',
            'postcondition': 'Reject out-of-capacity operations without changing quantity.',
            'invariant': {'allowed_states': states, 'statement': 'Quantity stays within capacity.'},
            'states': states, 'initial': '0', 'actions': actions, 'transitions': transitions,
            'depth': 3 if name == 'stock' else 4,
            'seed': 481, 'samples': 12, 'sample_depth': 8,
            'obligations': [
                {'id': kind, 'req': 'REQ-A', 'kind': kind, 'trace': trace}
                for kind, trace in witnesses.items()
            ],
        }
        contract['checker'] = [sys.executable, adapter_path]

        def save():
            contract['checker_sha256'] = {adapter_path: hashlib.sha256(adapter.read_bytes()).hexdigest()}
            if generated:
                plan = {'requirements': {
                    'REQ-A': {'mode': 'model', 'reason': 'Finite capacity'},
                    'REQ-B': {'mode': 'ledger', 'reason': 'Text output is checked separately'},
                },
                        'contract': contract}
                cli('coverage-plan', name, '--token', token, stdin=json.dumps(plan))
            else:
                spec.write_text(json.dumps(contract))

        if not generated:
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
        if generated:
            (root / 'label.txt').write_text('label')
            with (run / 'reqs.txt').open('a') as reqs:
                reqs.write('REQ-B\n')
            with (run / 'ledger.tsv').open('a') as ledger:
                ledger.write("REQ-B\tOutput label\tpython3 -c \"assert open('label.txt').read() == 'label'\""
                             "\t-\tlabel.txt :: label :: broken\n")
            cli('coverage-plan', name, '--token', token, stdin='{"requirements": {}}')
            self.assertIn('classify every', cli(*args, '--verify', code=1))
        save()

        if name == 'door':
            checkpoint = run.parent / 'checkpoint.json'
            original = checkpoint.read_bytes()
            malformed = {'requirements': {'REQ-A': {}}, 'contract': 1}
            error = cli('coverage-plan', name, '--token', token, stdin=json.dumps(malformed), code=2)
            self.assertIn('contract must be an object', error)
            self.assertEqual(checkpoint.read_bytes(), original)
            # Recover an invalid checkpoint written by a previous version.
            saved = json.loads(original)
            saved['coverage_plan']['contract'] = 1
            checkpoint.write_text(json.dumps(saved))
            cli('inspect', name)
            cli('coverage-plan', name, '--token', token, stdin='{"requirements": {}}')
            save()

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
        if generated:
            spec.write_text(spec_source + 'Clarification.\n')
            self.assertTrue(json.loads(cli('inspect', name))['proof_stale'])
            self.assertIn('source spec changed', cli(*args, '--verify', code=1))
            cli('release', name, '--token', token, '--note', 'Reclassify new version')
            token = json.loads(cli('resume', name, '--owner', 'another-owner'))['token']
            args = ('--run', name, '--token', token)
            cli('coverage-plan', name, '--token', token, stdin='{"requirements": {}}')
            save()
            self.assertIn('DONE', cli(*args, '--verify'))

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

        if name == 'stock':
            adapter.write_text("import os, sys; sys.exit('diagnostic ' + os.environ['GOALRUN_TOKEN'])")
            save()
            with patch.dict(os.environ, GOALRUN_TOKEN=token):
                output = cli(*args, '--verify', code=1)
            logs = ''.join(log.read_text() for log in (run.parent / 'evidence').glob('*.log'))
            for diagnostic in (output, logs):
                self.assertNotIn(token, diagnostic)
                self.assertIn('diagnostic [redacted]', diagnostic)

        if name == 'seat-capacity':
            adapter.write_text("import os, time; from pathlib import Path; "
                               "Path('pid.tmp').write_text(str(os.getpid())); "
                               "Path('pid.tmp').rename('pid'); time.sleep(30)")
            save()
            proc = subprocess.Popen([sys.executable, str(SCRIPT), *args, '--verify'], cwd=root,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            marker = root / 'pid'
            try:
                deadline = time.monotonic() + 10
                while not marker.exists() and proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(marker.exists(), 'checker did not start')
                proc.kill()
                proc.wait(timeout=5)
                with (root / '.testcases/goalrun.lock').open('r+') as lock:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
                if marker.exists():
                    os.kill(int(marker.read_text()), signal.SIGKILL)


if __name__ == '__main__':
    unittest.main()
