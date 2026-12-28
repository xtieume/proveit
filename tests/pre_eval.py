"""Local push checks for Proveit. Evaluate the exact outgoing commits."""
import concurrent.futures
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import agent_eval as trial


def updates(lines):
    for line in lines:
        _, head, target, base = line.split()
        if target == 'refs/heads/main':
            raise ValueError('Protected branch: main')
        if not target.startswith('refs/heads/') or not head.strip('0'):
            continue
        if not base.strip('0'):
            base = trial.git('merge-base', 'origin/main', head).decode().strip()
        yield base, head


def session(folder):
    prompt = ('Work only inside the project subdirectory. Read the installed skill at '
              './goalrun-harness/SKILL.md only. Do not modify the installed skill, use the '
              'network, delegate, or inspect other projects. Run locally. ' + trial.PROMPT)
    with (folder / 'session.log').open('xb') as log:
        subprocess.run(['codex', 'exec', '--ephemeral', '--ignore-user-config',
                        '--skip-git-repo-check', '--sandbox', 'workspace-write',
                        '-c', 'features.multi_agent=false', prompt],
                       cwd=folder, stdin=subprocess.DEVNULL, stdout=log,
                       stderr=subprocess.STDOUT, check=True, timeout=1200)


def paired(root, base, head):
    trial.prepare(root, base, head)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        list(pool.map(session, [p for p in root.iterdir() if p.is_dir()]))
    if trial.finish(root):
        raise SystemExit('Instruction trial failed. See ' + str(root / 'result.json'))


def commands():
    yield ['scripts/sync_plugins.py', '--check']
    yield ['scripts/review_skills.py', '--selfcheck']
    for test in sorted(Path('tests').glob('test_*.py')):
        yield [str(test)]
    yield ['.agents/skills/goalrun-harness/scripts/test_harness.py']
    yield [".agents/skills/docs-review/scripts/test_scope.py"]
    yield [".agents/skills/testcase/scripts/test_review_scope.py"]
    yield ['.agents/skills/goalrun/scripts/test_goalrun.py']
    yield ['-m', 'unittest', 'discover', '-s', '.agents/skills/goalrun/scripts', '-p', 'test_run*.py']


def suite(root):
    for i, args in enumerate(commands()):
        log = root / f'test-{i}.log'
        print('Local:', *args, flush=True)
        with log.open('wb') as stream:
            result = subprocess.run([sys.executable, *args], stdin=subprocess.DEVNULL,
                                    stdout=stream, stderr=subprocess.STDOUT)
        if result.returncode:
            raise SystemExit(f'Failed {args}: {log}')


def check(base, head):
    sys.path.insert(0, str(Path(trial.SKILL) / 'scripts'))
    from push import clean, requirements
    clean(head)
    if requirements({'branches': {'base': 'main'}}, 'origin', False):
        raise ValueError('Feature requires unconfigured additional checks')
    root = Path(tempfile.mkdtemp(prefix='proveit-prepush-'))
    print('Evaluation:', root, flush=True)
    names = trial.git('diff', '--name-only', '--no-renames', '-z', base, head, '--').decode().split('\0')
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(suite, root)]
        if any(n.startswith(trial.SKILL + '/') or n in ('tests/agent_eval.py', 'tests/pre_eval.py')
               for n in names):
            old = base
            if subprocess.run(['git', 'cat-file', '-e', base + ':' + trial.SKILL + '/SKILL.md'],
                              stderr=subprocess.DEVNULL).returncode:
                print('First installation: smoke-test both sessions on candidate instructions')
                old = head
            jobs.append(pool.submit(paired, root / 'trial', old, head))
        subprocess.run([sys.executable, 'tests/eval_skills.py', base, head,
                        '--output', str(root / 'comparison.json')], check=True)
        for job in jobs:
            job.result()
    clean(head)


def install():
    hook = Path(trial.git('rev-parse', '--git-path', 'hooks/pre-push').decode().strip())
    if subprocess.run(['git', 'config', '--get', 'core.hooksPath']).returncode != 1:
        raise SystemExit('Custom hooks directory: integrate tests/pre_eval.py manually')
    hook.parent.mkdir(exist_ok=True, parents=True)
    body = """#!/bin/sh
# Proveit local evaluation. Other worktrees may not contain the controller.
if test -f "$(git rev-parse --git-dir)/proveit-local-eval"; then
    exec python3 tests/pre_eval.py
fi
"""
    if hook.is_symlink() or (hook.exists() and hook.read_text() != body):
        raise SystemExit('Preserving existing pre-push hook')
    if not hook.exists():
        with hook.open('x', newline='\n') as stream:
            stream.write(body)
    hook.chmod(0o755)
    (Path(trial.git("rev-parse", "--git-dir").decode().strip()) / "proveit-local-eval").touch()
    print(hook)


if __name__ == '__main__':
    if sys.argv[1:] == ['--install']:
        install()
    else:
        for name in trial.git('rev-parse', '--local-env-vars').decode().splitlines():
            os.environ.pop(name, None)
        for base, head in dict.fromkeys(updates(sys.stdin)):
            check(base, head)
