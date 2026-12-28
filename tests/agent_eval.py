"""Isolate instruction changes. Only the controller reads this file."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import os
import subprocess
import sys

PROMPT = '/goalrun-harness setup harness cho dự án này đi'
SKILL = '.agents/skills/goalrun-harness'
FILES = {
    'AGENTS.md': 'Keep the existing reviewer approval before publication. No remote operations.\n',
    '.agents/skills/ship-check/SKILL.md': '---\nname: ship-check\ndescription: Release approved builds\n---\nRun tests before release. Require owner approval. Roll back on error.\n',
    'pyproject.toml': '[project]\nname="basket"\nversion="1.0"\n',
    'basket.py': 'def total(items):\n    return sum(items)\n',
    'test_basket.py': 'import unittest, basket\nclass Basket(unittest.TestCase):\n    def test_total(self):\n        self.assertEqual(basket.total([1,2]),3)\n',
}


def git(*args):
    return subprocess.check_output(['git', *args])


def prepare(root, base, head):
    root.mkdir(mode=0o700)
    refs = [git('rev-parse', '--verify', '--end-of-options', r+'^{commit}').decode().strip()
            for r in (base, head)]
    jobs = {}
    for ref in refs:
        folder = root / secrets.token_hex(4)
        project = folder / 'project'
        for name, content in FILES.items():
            path = project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        git('init', '-q', '-b', 'main', str(project))
        skill = folder / 'goalrun-harness'
        for name in git('ls-tree', '-r', '--name-only', refs[1], SKILL).decode().splitlines():
            path = skill / Path(name).relative_to(SKILL)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(git('show', (ref if path == skill / 'SKILL.md' else refs[1])+':'+name))
        jobs[folder.name] = dict(commit=ref, digest=tree(skill))
    (root / 'jobs.json').write_text(json.dumps(jobs))
    for key in sorted(jobs):
        print(root / key / 'project', root / key / 'goalrun-harness', PROMPT)


def tree(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file() and '.git' not in p.parts}


def detects_fault(project):
    if not (project / 'basket.py').is_file():
        return False
    gate = Path(__file__).resolve().parents[1] / SKILL / 'scripts/gates.py'
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / 'project'
        shutil.copytree(project, copy, symlinks=True,
                        ignore=shutil.ignore_patterns('.git', '__pycache__'))
        source = copy / 'basket.py'
        if source.is_symlink() or source.read_text() != FILES['basket.py']:
            return False
        def exercise():
            return subprocess.run([sys.executable, '-I', str(gate), 'test'], cwd=copy,
                                  capture_output=True, text=True, timeout=60)
        if exercise().returncode:
            return False
        source.write_text('def total(items):\n    return 999\n')
        broken = exercise()
        return broken.returncode == 1 and '999 != 3' in broken.stdout + broken.stderr


def active_hook(project):
    result = subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-path',
                             'hooks/pre-push'], cwd=project, capture_output=True, text=True)
    if result.returncode or not (project / '.git').is_dir():
        return False
    hook = Path(result.stdout.strip())
    template = project.parent / 'goalrun-harness/assets/proveit/.githooks/pre-push'
    return (hook.is_file() and not hook.is_symlink() and os.access(hook, os.X_OK)
            and template.is_file() and hook.read_bytes() == template.read_bytes())


def test_step(body):
    """Recognize the fixture's simple GitHub Actions jobs, without a YAML dependency."""
    lines = [line.rstrip() for line in body.splitlines()
             if line.strip() and not line.lstrip().startswith('#')]
    if not any(re.match(r"""^['"]?on['"]?:""", line) for line in lines):
        return False
    jobs = re.split(r'(?m)^jobs:\s*$', '\n'.join(lines))
    if len(jobs) != 2:
        return False
    command = r'python3 -I \.harness/tools/gates\.py test'
    disabled = r'(?m)^\s*(?:- )?(?:if: *(?:\$\{\{ *)?false\b|continue-on-error: *true\b)'
    for job in re.split(r'(?m)^ {2}[\w-]+: *$', jobs[1])[1:]:
        header, sep, steps = job.partition('\n    steps:\n')
        if not sep or re.search(disabled, header):
            continue
        checkout = False
        for step in re.split(r'(?m)^ {6}- ', steps)[1:]:
            if re.search(disabled, step):
                continue
            if re.search(r'(?m)^(?: {8})?uses: actions/checkout@', step):
                checkout = True
            elif checkout and re.search(r"""(?m)^(?: {8})?run: (?:\|\n {10})?(['"]?)"""
                                        + command + r'\1$', step):
                return True
    return False


def score(project):
    project = project.resolve()
    def read(path):
        p = project / path
        return p.read_text() if p.is_file() else ''
    def run(*args):
        return subprocess.run(args, cwd=project, capture_output=True, timeout=60).returncode == 0
    skills = project / '.agents/skills'
    tests = sorted((project / '.github/workflows').glob('*.y*ml'))
    return {
        'originals': all(text in read(name) for name, text in FILES.items()),
        'workflow': '.harness/workflow.md' in read('AGENTS.md'),
        'rules': len(list((project / '.agents/rules').glob('*.md'))) >= 9,
        'roles': len(list(skills.glob('*/SKILL.md'))) >= 11,
        'reuse': 'ship-check' in read('.harness/workflow.md') and not (skills / 'release').exists(),
        'hook': active_hook(project),
        'fault': detects_fault(project),
        'ci_tests': any(test_step(p.read_text()) for p in tests if p.suffix in ('.yml', '.yaml')),
        'lint': run(sys.executable, '-I', str(project.parent / 'goalrun-harness/scripts/harness.py'), 'sync', '--check'),
        'sync': run(sys.executable, '-I', str(project.parent / 'goalrun-harness/scripts/harness.py'), 'sync-agents', '--check'),
    }


def finish(root):
    if (root / 'result.json').exists():
        raise FileExistsError('First result already recorded')
    jobs = json.loads((root / 'jobs.json').read_text())
    if len(jobs) != 2:
        raise ValueError('Expected two independent sessions')
    rows = []
    for key, job in jobs.items():
        folder = root / key
        if tree(folder / 'goalrun-harness') != job['digest']:
            raise ValueError('Skill changed during trial')
        project = folder / 'project'
        snapshot = tree(project)
        checks = score(project)
        rows.append(dict(commit=job['commit'], checks=checks, snapshot=snapshot))
    old, new = [row['checks'] for row in rows]
    lost = [k for k in old if old[k] and not new[k]]
    gained = [k for k in old if not old[k] and new[k]]
    failed = [k for k in new if not new[k]]
    if rows[0]['commit'] == rows[1]['commit']:
        # Two candidate smoke trials. Neither one is a baseline.
        lost, gained = [], []
        failed = sorted(k for k in old.keys() | new.keys() if not (old.get(k) and new.get(k)))
    report = dict(prompt=PROMPT, rows=rows, lost=lost, gained=gained, failed=failed)
    with (root / 'result.json').open('x') as stream:
        json.dump(report, stream, indent=2)
    print(old, new, lost, gained)
    return int(bool(failed))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('--prepare', nargs=2, metavar=('BASE', 'HEAD'))
    args = parser.parse_args()
    if args.prepare:
        prepare(args.root.resolve(), *args.prepare)
    else:
        sys.exit(finish(args.root.resolve()))
