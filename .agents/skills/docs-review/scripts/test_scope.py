import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class Review(unittest.TestCase):
    def test_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            cmd = [sys.executable, str(Path(__file__).with_name('check_scope.py')), 'scope.json']

            def invoke(*args, status=0):
                p = subprocess.run(cmd + list(args), cwd=tmp, capture_output=True, text=True)
                self.assertEqual(p.returncode, status, p.stderr)
                return json.loads(p.stdout)

            def save(name, data):
                (path / name).write_text(json.dumps(data))

            (path / 'spec.md').write_text('reservation')
            rows = {'REQ-A': {'claim': 'reserve'}, 'REQ-B': {'claim': 'pay', 'depends': ['REQ-A']},
                    'REQ-C': {'claim': 'notify'}}
            save('scope.json', {'sources': ['spec.md'], 'rows': rows})
            plan = invoke()
            self.assertEqual(plan['required'], sorted(rows))
            completed = dict(reviewed=sorted(rows), snapshot=plan['snapshot'], findings=['REQ-A'], blocked=[])
            save('review.json', completed)
            first = invoke('--review', 'review.json', status=1)
            save('first.json', first)
            previous = ['--previous', 'first.json']
            self.assertEqual(invoke(*previous, status=1)['state'], 'rebuild')
            rows['REQ-A']['claim'] = 'reserve once'
            save('scope.json', {'sources': ['spec.md'], 'rows': rows})
            delta = invoke(*previous)
            self.assertEqual(delta['required'], ['REQ-A', 'REQ-B'])
            check = previous + ['--review', 'review.json']
            self.assertEqual(invoke(*check, status=2)['state'], 'invalid')
            completed.update(snapshot=delta['snapshot'], reviewed=['REQ-A'], findings=[])
            save('review.json', completed)
            invoke(*check, status=2)
            completed['reviewed'].append('REQ-B')
            save('review.json', completed)
            last = invoke(*check)
            self.assertEqual(last['state'], 'converged')
            save('last.json', last)
            self.assertEqual(invoke('--previous', 'last.json')['state'], 'reuse')
            (path / 'spec.md').write_text('new policy')
            self.assertEqual(invoke(*previous)['required'], sorted(rows))
            rows['REQ-B']['depends'] = ['REQ-Z']
            save('scope.json', {'sources': ['spec.md'], 'rows': rows})
            invoke(status=2)


if __name__ == '__main__':
    unittest.main()
