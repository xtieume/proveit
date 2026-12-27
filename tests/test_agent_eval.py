import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import agent_eval as trial


class IndependentTrial(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        jobs = {k: dict(commit=k, digest={}) for k in ('a', 'b')}
        (self.root / 'jobs.json').write_text(json.dumps(jobs))

    def test_blank(self):
        self.assertFalse(any(trial.score(self.root).values()))

    def test_loss_and_freeze(self):
        with patch.object(trial, 'score', side_effect=[{'a': True}, {'a': False}]):
            self.assertEqual(trial.finish(self.root), 1)
        result = self.root / 'result.json'
        self.assertEqual(json.loads(result.read_text())['lost'], ['a'])
        with self.assertRaises(FileExistsError):
            trial.finish(self.root)

    def test_generated_controls(self):
        import shutil
        import subprocess
        import sys
        source = Path(__file__).resolve().parents[1] / trial.SKILL
        skill = self.root / 'goalrun-harness'
        shutil.copytree(source, skill)
        project = self.root / 'project'
        project.mkdir()
        subprocess.run(['git', 'init', '-q'], cwd=project, check=True)
        subprocess.run([sys.executable, '-I', str(skill / 'scripts/harness.py'), 'setup'],
                       cwd=project, capture_output=True, check=True)
        checks = trial.score(project)
        self.assertTrue(checks['lint'] and checks['sync'])
        self.assertFalse(checks['originals'])

    def test_controls(self):
        import sys
        hook = self.root / '.git/hooks/pre-push'
        hook.parent.mkdir(parents=True)
        hook.write_text('#!/bin/sh\nexit 0\n')
        hook.chmod(0o644)
        self.assertFalse(trial.score(self.root)['hook'])
        for name in ('basket.py', 'test_basket.py'):
            (self.root / name).write_text(trial.FILES[name])
        folder = self.root / '.harness'
        folder.mkdir()
        profile = dict(checks={'unit': dict(argv=[sys.executable, '-m', 'py_compile', 'basket.py'],
                                           cwd='.', timeout=30)}, gates={'test': ['unit']})
        path = folder / 'profile.json'
        path.write_text(json.dumps(profile))
        self.assertFalse(trial.detects_fault(self.root))
        profile['checks']['unit']['argv'] = [sys.executable, '-m', 'unittest']
        path.write_text(json.dumps(profile))
        self.assertTrue(trial.detects_fault(self.root))

    def test_modified_skill(self):
        skill = self.root / 'a/goalrun-harness'
        skill.mkdir(parents=True)
        (skill / 'SKILL.md').write_text('changed')
        with self.assertRaises(ValueError):
            trial.finish(self.root)


if __name__ == '__main__':
    unittest.main()
