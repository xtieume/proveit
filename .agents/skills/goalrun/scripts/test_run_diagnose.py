"""Exercise diagnosis via real named checks, including a formerly caught fault."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class HistoryTests(unittest.TestCase):
    def test_legacy_and_replaced_breaks_do_not_count_as_escapes(self):
        import diagnose
        old = {'n': 1, 'cases': {'TC-1': {'req': 'REQ-1'}}, 'rows': {'R': 'VERIFIED'}}
        new = {'n': 2, 'cases': {'TC-1': {'req': 'REQ-2'}}, 'rows': {'R': 'HOLLOW'},
               'mutations': {'R': 'different-break'}}
        delta = diagnose.compare(old, new)
        self.assertFalse(delta['mutation_history_available'])
        self.assertEqual(delta['untracked'], ['TC-1'])
        self.assertEqual(delta['lost_case_links'], ['req-1'])
        old['mutations'] = {'R': 'original-break'}
        delta = diagnose.compare(old, new)
        self.assertEqual(delta['escaped'], [])
        self.assertEqual(delta['not_reverified'], ['R'])


class DiagnosisTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'price').write_text('100\n')
        self.call('goalrun', 'init', 'shop', '--goal', 'Charge once')
        self.token = json.loads(self.call('goalrun', 'resume', 'shop', '--owner', 'tester'))['token']
        self.run_dir = self.root / '.testcases/runs/shop'

    def call(self, script, *args, code=0):
        result = subprocess.run([sys.executable, str(Path(__file__).with_name(script + '.py')), *args],
                                cwd=self.root, timeout=20, text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def test_preflight_before_any_check(self):
        readings = self.root / 'probe.json'
        readings.write_text(json.dumps({
            'REQ-ID': {'correct': {'guest': 'A'}, 'wrong': {'guest': 'A'}, 'fields': ['intent']},
            'REQ-FEE': {'correct': {'amount': 100}, 'wrong': {'amount': 200}, 'fields': ['amount']},
            'REQ-STATUS': {'correct': {'phase': 'closed'}, 'wrong': {'phase': 'closed'}, 'fields': ['phase']},
        }))
        data = json.loads(self.call('diagnose', 'shop', '--probes', str(readings)))
        self.assertEqual(data['probes']['REQ-ID']['missing'], ['intent'])
        self.assertEqual(data['probes']['REQ-FEE']['different'], ['amount'])
        self.assertEqual(data['probes']['REQ-STATUS']['different'], [])
        self.assertNotIn(self.token, str(data))
        self.assertNotIn('done', data)
        readings.write_text('{}')
        self.call('diagnose', 'shop', '--probes', str(readings), code=2)

    def test_changed_case_and_lost_detection(self):
        (self.run_dir / 'goalrun/reqs.txt').write_text('REQ-FEE\n')
        ledger = self.run_dir / 'goalrun/ledger.tsv'
        cases = self.run_dir / 'testcase/testcases.md'
        cases.parent.mkdir(exist_ok=True)
        cases.write_text('| ID | Req | Steps | Expected Result | Distinguishes from | Evidence |\n'
                         '|---|---|---|---|---|---|\n'
                         '| TC-1 | REQ-FEE | pay twice | 100 | double charge | IMG |\n'
                         '| TC-2 | REQ-FEE | pay | 100 | no charge | - |\n')
        ledger.write_text('REQ-FEE\tPrice\tgrep -qx 100 price\t-\tprice :: 100 :: 200\n')
        self.call('goalrun', '--run', 'shop', '--token', self.token, '--verify', 'REQ-FEE')
        cases.write_text(cases.read_text().split('| TC-2')[0].replace('pay twice', 'pay once'))
        ledger.write_text(ledger.read_text().replace('grep -qx 100 price', 'test -s price'))
        for _ in range(2):
            self.call('goalrun', '--run', 'shop', '--token', self.token, '--verify', 'REQ-FEE', code=1)
        before = (self.run_dir / 'checkpoint.json').read_bytes()
        data = json.loads(self.call('diagnose', 'shop', '--since', '1'))
        self.assertEqual(data['comparison']['changed']['TC-1'], ['steps'])
        self.assertEqual(data['comparison']['removed'], {'TC-2': 'REQ-FEE'})
        self.assertEqual(data['comparison']['escaped'], ['REQ-FEE'])
        self.assertEqual(data['actions']['REQ-FEE']['status'], 'HOLLOW')
        self.assertTrue(data['actions']['REQ-FEE']['repeated'])
        self.assertEqual(data['missing_artifacts'][0]['tc'], 'TC-1')
        self.assertEqual(before, (self.run_dir / 'checkpoint.json').read_bytes())
        self.call('diagnose', 'shop', '--since', '99', code=2)
