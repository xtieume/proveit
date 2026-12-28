"""Measure browser and PostgreSQL sample with named goalrun and two mutations."""

import argparse
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

from database import HERE

REPO = HERE.parents[2]
GOALRUN = REPO / '.agents/skills/goalrun/scripts/goalrun.py'


def verify(root, output):
    for file in HERE.iterdir():
        if file.is_file():
            shutil.copy2(file, root / file.name)

    def cli(*args):
        process = subprocess.run([sys.executable, str(GOALRUN), *args], cwd=root,
                                 text=True, capture_output=True, timeout=180)
        if process.returncode:
            raise RuntimeError(process.stdout + process.stderr)
        return process.stdout

    cli('init', 'booking-system', '--goal', 'Verify booking UI, API and PostgreSQL',
        '--spec', 'matrix.md')
    token = json.loads(cli('resume', 'booking-system', '--owner', 'booking-sample'))['token']
    run = root / '.testcases/runs/booking-system'
    requirements = {
        'REQ-UI': 'Desktop and mobile interaction, state, API and DB agreement',
        'REQ-RACE': 'Concurrent booking and idempotent payment transactions',
    }
    (run / 'goalrun/reqs.txt').write_text(''.join(f'{key}: {description}\n'
                                               for key, description in requirements.items()))
    (run / 'testcase/testcases.md').write_text(
        '| ID | Req | Category | Test Case | Preconditions | Steps | Expected Result | '
        'Distinguishes from | Priority | Automatable |\n'
        '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n'
        '| TC-UI-001 | REQ-UI | Boundary | Browser matrix | PostgreSQL fixture | Run browser tests | '
        'Both viewports match API and committed data | Responsive overflow | P1 | Y |\n'
        '| TC-RACE-001 | REQ-RACE | Error | Concurrent schedules | PostgreSQL fixture | '
        'Overlap two real transactions | Independent read matches valid outcomes | '
        'Wrong payment amount after commit | P0 | Y |\n')
    browser = shlex.join([sys.executable, 'run_browser.py', str(output)])
    race = shlex.join([sys.executable, 'run_concurrency.py', '--rounds', '8'])
    rows = [
        ('REQ-UI', browser,
         'index.html :: main { max-width: 42rem; :: main { min-width: 200vw; max-width: 42rem;'),
        ('REQ-RACE', race,
         'postgres.sql :: SET captured = 100, :: SET captured = 0,'),
    ]
    (run / 'goalrun/ledger.tsv').write_text(''.join(
        f'{req}\t{requirements[req]}\t{command}\t-\t{mutation}\n'
        for req, command, mutation in rows))
    args = ('--run', 'booking-system', '--token', token)
    print(cli(*args, '--lint-ledger'), end='')
    result = cli(*args, '--verify')
    print(result, end='')
    assert any(line.startswith('DONE') for line in result.splitlines()), result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    # Retain normal Node package resolution when Playwright is installed above
    # the repository. The sibling project is removed on exit.
    with tempfile.TemporaryDirectory(prefix='booking-system-', dir=REPO.parent) as directory:
        verify(Path(directory), args.output.resolve())
