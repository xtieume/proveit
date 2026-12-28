import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PUSH = Path(__file__).resolve().parents[1] / '.agents/skills/goalrun-harness/scripts/push.py'


class Push(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.record = self.root / '.harness/features/F-0001/feature.json'
        self.record.parent.mkdir(parents=True)
        self.record.write_text(json.dumps(dict(id="F-0001", revision=2, allowed_paths=["src/**"],
                                               required_checks=["sample"])))
        (self.root / '.harness/profile.json').write_text(json.dumps({
            'branches': {'base': 'stable', 'protected': ['stable']},
            'gates': {'pre-push': ['sample']},
            'checks': {'sample': {'argv': [sys.executable, '-c', 'import os; assert "GIT_DIR" not in os.environ; print("once")']}}
        }))
        (self.root / 'src').mkdir()
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.base = self.git('rev-parse', 'HEAD')
        self.git('update-ref', 'refs/remotes/origin/stable', self.base)
        (self.root / 'src/demo').write_text('change')
        self.git('add', '.')

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True).strip()

    def push(self, ok, branch='demo', sha=None, remote='origin', delivery=False):
        line = f"HEAD {sha or self.git('rev-parse', 'HEAD')} refs/heads/{branch} {'0'*40}\n"
        flags = ['--delivery'] if delivery else []
        p = subprocess.run([sys.executable, '-I', PUSH, *flags, '--', remote], input=line, text=True,
                           cwd=self.root, capture_output=True, env={**os.environ, "GIT_DIR": str(self.root / ".git")})
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        return p

    def test_named_remote_and_verification_runner(self):
        self.git("update-ref", "-d", "refs/remotes/origin/stable")
        self.git("update-ref", "refs/remotes/upstream/stable", self.base)
        path = self.root / ".harness/profile.json"
        profile = json.loads(path.read_bytes())
        profile["verification"] = {"runners": {"sample": profile["checks"].pop("sample")}}
        profile["gates"]["pre-push"] = []
        path.write_text(json.dumps(profile))
        # Commit the fixture as the remote baseline before adding the feature.
        self.git("commit", "-qm", "profile", "--", ".harness/profile.json")
        self.git("update-ref", "refs/remotes/upstream/stable", self.git("rev-parse", "HEAD"))
        self.git("commit", "-qm", "change", "-m", "Feature: F-0001 r2")
        self.assertEqual(self.push(True, remote="upstream").stdout.count("once"), 1)

    def test_empty_remote_only(self):
        self.git("commit", "-qm", "bootstrap")
        self.git("update-ref", "-d", "refs/remotes/origin/stable")
        with tempfile.TemporaryDirectory() as upstream:
            self.git("init", "--bare", upstream)
            self.git("remote", "add", "origin", upstream)
            self.push(True)
            self.git("push", upstream, "HEAD:refs/heads/other")
            self.push(False)

    def test_delivery_sync_precedes_project_checks(self):
        path = self.root / ".harness/profile.json"
        profile = json.loads(path.read_bytes())
        profile["automation"] = {"sync_before_delivery": True}
        path.write_text(json.dumps(profile))
        self.git("commit", "-qm", "profile", "--", ".harness/profile.json")
        self.git("update-ref", "refs/remotes/origin/stable", self.git("rev-parse", "HEAD"))
        self.git("commit", "-qm", "change", "-m", "Feature: F-0001 r2")
        # The fixture is missing generated configuration. Do not run its tests.
        rejected = self.push(False, delivery=True)
        self.assertIn("harness drift or policy error", rejected.stderr)
        self.assertNotIn("once", rejected.stdout)

    def test_guards_and_deduplication(self):
        self.git('commit', '-qm', 'change')
        self.push(False)
        self.git('commit', '--amend', '-qm', 'change\n\nFeature: F-0001 r1')
        self.push(False)
        self.git('commit', '--amend', '-qm', 'change\n\nFeature: F-0001 r2')
        self.assertEqual(self.push(True).stdout.count('once'), 1)
        self.push(False, branch='stable')
        rejected = self.push(False, remote="https://example.invalid/demo")
        self.assertNotIn("example.invalid", rejected.stderr)
        self.push(False, sha=self.base)
        (self.root / 'extra').write_text('unrelated')
        self.push(False)
        self.git('add', '.')
        self.git('commit', '-qm', 'more\n\nFeature: F-0001 r2')
        self.push(False)


if __name__ == '__main__':
    unittest.main()
