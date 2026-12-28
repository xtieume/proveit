"""Run spec, model-based coverage, counterexample and goalrun mutation in a temp project."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import tempfile
import time

from model import ACTIONS, INITIAL, domain, key

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2] / '.agents/skills/goalrun/scripts'
REGRESSION = json.loads((HERE / 'late-capture.json').read_text())
ORIGINAL = '            order.captured += 100'
MUTANT = ('            order.captured += 200 if self.retry_count[index] >= 2 '
          "and order.status == 'closed' and any(o.status == 'held' for o in self.orders) else 100")


def run(root, report_path=None):
    started = time.monotonic()
    for name in ('booking.py', 'adapter.py', 'spec.md'):
        shutil.copy2(HERE / name, root / name)

    def cli(script, *args, code=0, stdin=None):
        result = subprocess.run([sys.executable, str(script), *args], cwd=root,
                                capture_output=True, text=True, timeout=30, input=stdin)
        if result.returncode != code:
            raise RuntimeError(result.stdout + result.stderr)
        return result.stdout

    edges, allowed, witnesses = domain()
    obligations = []

    def obligation(kind, trace, req='REQ-FLOW'):
        obligations.append({'id': f'OB-{len(obligations) + 1}', 'req': req,
                            'kind': kind, 'trace': trace})

    obligation('partition', ('0:hold', '0:pay', '0:capture'))
    obligation('boundary', ('0:hold', 'tick', '0:pay', 'tick', '0:capture'), 'REQ-MONEY')
    obligation('boundary', ('0:hold', 'tick', '0:pay', '0:capture'), 'REQ-MONEY')
    obligation('failure', ('0:hold', 'tick', 'tick', '0:capture'), 'REQ-MONEY')
    obligation('combination', ('1:hold', '0:hold', '1:cancel', '0:hold'))
    obligation('failure', ('1:refund', '1:capture'))
    obligation('sequence', REGRESSION['trace'], 'REQ-MONEY')
    streams = (('0:hold', '0:pay', 'tick', 'tick', '0:capture', '0:refund'),
               ('1:hold', '1:cancel'))
    for positions in itertools.combinations(range(sum(map(len, streams))), len(streams[1])):
        first, second = map(iter, streams)
        obligation('combination', tuple(
            next(second if index in positions else first)
            for index in range(sum(map(len, streams)))))
    obligation('sequence', ('0:hold', '0:pay', '0:capture', '0:capture', '0:cancel',
                            '0:refund', '0:refund'), 'REQ-MONEY')
    for prefix in witnesses.values():
        for action in ACTIONS:
            obligation('transition', prefix + (action,))

    contract = {
        'version': '1', 'source': 'spec.md', 'approved_by': 'sample specification fixture',
        'assumptions': ['serial deterministic events', 'one intent per guest', 'two guests'],
        'precondition': 'A fresh two-guest booking service with one room.',
        'postcondition': 'Return event acceptance plus both customer statuses and account balances.',
        'invariant': {'statement': 'No overbooking, double capture or double refund',
                      'allowed_states': allowed},
        'states': list(edges), 'initial': key(INITIAL), 'actions': ACTIONS,
        'transitions': edges, 'depth': 3, 'seed': 401, 'samples': 160, 'sample_depth': 11,
        'obligations': obligations, 'checker': [sys.executable, 'adapter.py'],
        'checker_sha256': {'adapter.py': hashlib.sha256((root / 'adapter.py').read_bytes()).hexdigest()},
    }
    spec = 'spec.md'
    implementation = root / 'booking.py'
    original = implementation.read_text()
    mutated = original.replace(ORIGINAL, MUTANT)
    assert mutated != original
    implementation.write_text(mutated)

    short = [trace for length in range(1, 4) for trace in itertools.product(ACTIONS, repeat=length)]
    response = subprocess.run([sys.executable, 'adapter.py'], cwd=root, input=json.dumps(short),
                              text=True, capture_output=True, check=True, timeout=30)
    actual = json.loads(response.stdout)
    assert len(actual) == len(short)
    for trace, observed in zip(short, actual):
        expected = []
        state = contract['initial']
        for event in trace:
            edge = edges[state][event]
            expected.append(edge)
            state = edge['next']
        assert expected == observed, trace
    print(f'Mutant passes all {len(short)} traces through depth 3.')

    goalrun = SCRIPTS / 'goalrun.py'
    cli(goalrun, 'init', 'booking', '--goal', 'Verify last-room booking', '--spec', spec)
    token = json.loads(cli(goalrun, 'resume', 'booking', '--owner', 'booking-sample'))['token']
    run_dir = root / '.testcases/runs/booking'
    ledger = run_dir / 'goalrun'
    (ledger / 'reqs.txt').write_text('REQ-FLOW: Booking event lifecycle\nREQ-MONEY: Capture and refund once\n')
    cases = run_dir / 'testcase/testcases.md'
    cases.write_text(
        '| ID | Req | Category | Test Case | Preconditions | Steps | Expected Result | '
        'Distinguishes from | Priority | Automatable | Evidence |\n'
        '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n'
        '| TC-FLOW-001 | REQ-FLOW | Negative | Last room | Fresh room | '
        'A holds then B tries to hold | A succeeds and B is rejected | Double hold | P0 | Y | LOG |\n'
        '| TC-MONEY-001 | REQ-MONEY | Boundary | Capture across expiry | Fresh room | '
        'Hold, tick, pay; compare capture before and after the second tick | '
        'Before expiry confirms; after expiry queues refund; both capture 100 once | '
        'Off-by-one expiry | P0 | Y | LOG |\n'
        '| TC-MONEY-002 | REQ-MONEY | Negative | Expired without intent | Fresh room | '
        'Hold, tick twice without pay, then capture | Rejected; zero captured or refunded | '
        'Any expired order captures | P0 | Y | LOG |\n'
        '| TC-MONEY-003 | REQ-MONEY | State | Retry then late capture | Fresh room | '
        'Hold, pay, retry twice, tick twice, B holds, A captures | '
        'A captures 100 and queues refund; B retains hold | History-dependent overcharge | P0 | Y | LOG |\n')
    summarize = SCRIPTS.parents[1] / 'testcase/scripts/summarize.py'
    cli(summarize, str(cases), '--requirements', str(ledger / 'reqs.txt'))
    checker = SCRIPTS / 'contract_coverage.py'
    # The agent-authored model is attached to the original spec. Keep a
    # separate checker input for the targeted REQ-MONEY mutation.
    checker_spec = 'money-check.contract.json'
    (root / checker_spec).write_text(json.dumps(contract))
    command = shlex.join([sys.executable, str(checker), checker_spec])
    # The normal ledger checks are independent rows with distinct assertions.
    flow = f'{sys.executable} -c "from booking import Booking; b=Booking(); assert b.event(\'0:hold\')"'
    rows = [
        {'req': 'REQ-FLOW', 'what': 'Booking event lifecycle', 'check': flow,
         'break': "booking.py :: order.status = 'held' :: return False"},
        {'req': 'REQ-MONEY', 'what': 'Capture and refund once', 'check': command,
         'break': f'booking.py :: {ORIGINAL.strip()} :: {MUTANT.strip()}'},
    ]
    invalid = cli(goalrun, 'write-ledger', 'booking', '--token', token,
                  stdin=json.dumps(rows[:1]), code=2)
    assert not (ledger / 'ledger.tsv').exists(), invalid
    cli(goalrun, 'write-ledger', 'booking', '--token', token, stdin=json.dumps(rows))
    args = ('--run', 'booking', '--token', token)
    cli(goalrun, 'coverage-plan', 'booking', '--token', token, stdin='{"requirements": {}}')
    plan = {'contract': contract, 'requirements': {
        'REQ-FLOW': {'mode': 'model', 'reason': 'Finite booking lifecycle'},
        'REQ-MONEY': {'mode': 'model', 'reason': 'Bounded observable money state'},
    }}
    cli(goalrun, 'coverage-plan', 'booking', '--token', token, stdin=json.dumps(plan))
    cli(goalrun, *args, '--lint-ledger')
    found = cli(goalrun, *args, '--verify', code=1)
    assert 'counterexample seed=401' in found, found
    assert str(tuple(REGRESSION['trace'])) in found, found
    for amount in REGRESSION['captured_cents'].values():
        assert f',refund_due,{amount},' in found.replace('"', ''), found
    print(found.strip())
    implementation.write_text(original)
    verified = cli(goalrun, *args, '--verify')
    assert any(line.startswith('DONE') for line in verified.splitlines()), verified
    print(verified.strip())
    report = cli(goalrun, 'report', 'booking', '--format', 'md', '--out', '-')
    assert 'REQ-FLOW' in report and 'REQ-MONEY' in report, report
    if report_path:
        report_path.write_text(report)
    print(f'Sample completed in {time.monotonic() - started:.2f} seconds.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, help='save the generated Markdown report')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='booking-coverage-') as directory:
        run(Path(directory), args.report)
