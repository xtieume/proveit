"""The checker's own executable stales a proof when swapped, even outside the walk.

checker_sha256 pins the declared entrypoint, but a contract can run through a
program (checker[0]) that lives under .testcases/ — outside the workspace source
walk — and carry the real logic. Swapping that program must stale the proof, for
both an explicit .contract.json and an auto-generated coverage plan."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('goalrun.py')
LIMIT = 2
ACTIONS = ['+1', '+2', '-1', '-2']

CHECKER = '''#!/usr/bin/env python3
import json, sys
LIMIT = {limit}
def observe(trace):
    held = 0; out = []
    for action in trace:
        candidate = held + int(action); accept = 0 <= candidate <= LIMIT
        if accept: held = candidate
        out.append({{"next": str(held), "accept": accept}})
    return out
json.dump([observe(t) for t in json.load(sys.stdin)], sys.stdout)
'''


class CheckerProgramStaleTests(unittest.TestCase):
    def test_explicit_contract(self):
        self.exercise(generated=False)

    def test_generated_coverage_plan(self):
        self.exercise(generated=True)

    def exercise(self, generated):
        with tempfile.TemporaryDirectory(prefix='checker') as tmp:
            root = Path(tmp)

            def cli(*args, code=0, stdin=None):
                result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=root,
                                        capture_output=True, text=True, timeout=30, input=stdin)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                return result.stdout + result.stderr

            name = 'cap'
            # checker[0] lives under .testcases/, outside the workspace source walk,
            # and holds the real logic. checker[1] is the pinned declared entrypoint.
            (root / '.testcases').mkdir()
            program = root / '.testcases/check.py'
            program.write_text(CHECKER.format(limit=LIMIT))
            program.chmod(0o755)
            marker = root / '.testcases/marker.txt'
            marker.write_text('declared entrypoint\n')

            states = [str(i) for i in range(LIMIT + 1)]
            transitions = {s: {a: {'next': str(t) if 0 <= t <= LIMIT else s, 'accept': 0 <= t <= LIMIT}
                               for a in ACTIONS for t in [int(s) + int(a)]} for s in states}
            witnesses = {'partition': ('+1', '-1'), 'boundary': ('-1',), 'combination': ('+1', '+1'),
                         'transition': ('+1',), 'sequence': ('+1', '+1', '-1'), 'failure': ('-1', '-1')}
            contract = {
                'version': '1', 'source': 'fixture', 'approved_by': 'fixture',
                'assumptions': ['serial operations'], 'precondition': f'Capacity is {LIMIT}.',
                'postcondition': 'Reject out-of-capacity operations.',
                'invariant': {'allowed_states': states, 'statement': 'Quantity stays within capacity.'},
                'states': states, 'initial': '0', 'actions': ACTIONS, 'transitions': transitions,
                'depth': 2, 'seed': 7, 'samples': 8, 'sample_depth': 6,
                'obligations': [{'id': k, 'req': 'REQ-A', 'kind': k, 'trace': t}
                                for k, t in witnesses.items()],
                'checker': ['./.testcases/check.py', '.testcases/marker.txt'],
            }

            spec = root / ('cap.md' if generated else 'cap.contract.json')
            if generated:
                spec.write_text('# cap\nKeep held capacity within range.\n')

            def save():
                contract['checker_sha256'] = {
                    '.testcases/marker.txt': hashlib.sha256(marker.read_bytes()).hexdigest()}
                if generated:
                    cli('coverage-plan', name, '--token', token, stdin=json.dumps({
                        'requirements': {'REQ-A': {'mode': 'model', 'reason': 'Finite capacity'}},
                        'contract': contract}))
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
            if generated:
                cli('coverage-plan', name, '--token', token, stdin='{"requirements": {}}')
                save()
            args = ('--run', name, '--token', token)
            self.assertIn('DONE', cli(*args, '--verify'))
            self.assertFalse(json.loads(cli('inspect', name))['proof_stale'])

            # Swap the checker program's bytes while the pinned entrypoint and argv
            # strings stay identical. The proof must go stale.
            program.write_text(CHECKER.format(limit=999))
            program.chmod(0o755)
            self.assertTrue(json.loads(cli('inspect', name))['proof_stale'],
                            'swapping the checker program left the proof current')


if __name__ == '__main__':
    unittest.main()
