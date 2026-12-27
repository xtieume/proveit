import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / ".agents/skills/goalrun-harness/scripts/harness.py"


class Platforms(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.copy = self.root / ".harness/tools/harness.py"

    def call(self, *args, tool=TOOL, ok=True):
        p = subprocess.run([sys.executable, "-I", tool, *args, "--root", self.root],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode == 0, ok, p.stdout + p.stderr)

    def test_proveit(self):
        self.call("init", "--platform", "both")
        for action in ("sync", "sync-agents"):
            subprocess.run([self.root / "scripts/harness", action, "--check"],
                           cwd=self.root, check=True)
        for name in (".github/ISSUE_TEMPLATE/feature.yml", ".github/PULL_REQUEST_TEMPLATE.md"):
            self.assertEqual((ROOT / name).read_bytes(), (self.root / name).read_bytes())
        for name in (".gitlab/issue_templates/Feature.md", ".gitlab/merge_request_templates/Default.md"):
            self.assertEqual((ROOT / name).read_bytes(), (self.root / name).read_bytes())
        self.call("sync", "--check", tool=self.copy)
        (self.root / ".github/workflows/harness.yml").write_text("edited")
        self.call("sync", "--check", tool=self.copy, ok=False)
        self.call("sync", ok=False)
        self.assertEqual((self.root / ".github/workflows/harness.yml").read_text(), "edited")

    def test_existing_pipeline_with_include_list(self):
        ci = self.root / ".gitlab-ci.yml"
        original = "include:\n  - local: /existing.yml\ntest-job:\n  script: echo ok\n"
        ci.write_text(original)
        self.call("init")
        self.assertEqual(ci.read_text().replace('  - local: "/.gitlab/proveit.yml"\n', ''), original)
        self.call("sync", "--check", tool=self.copy)
        self.assertEqual(ci.read_text().count("/.gitlab/proveit.yml"), 1)

    def test_setup_gitlab_project_owned_jobs(self):
        self.call("setup", "--platform", "gitlab")
        ci = self.root / ".gitlab-ci.yml"
        self.assertIn("/.gitlab/proveit.yml", ci.read_text())
        updated = ci.read_text() + "unit:\n  script: python3 -m unittest\n"
        ci.write_text(updated)
        self.call("setup")
        self.call("sync", "--check", tool=self.copy)
        self.assertEqual(updated, ci.read_text())

    def test_gitlab(self):
        subprocess.run(["git","init","-q",self.root],check=True)
        subprocess.run(["git","-C",self.root,"remote","add","origin","git@gitlab.com:team/app.git"],check=True)
        ci = self.root / ".gitlab-ci.yml"
        ci.write_text("include: [local.yml]")
        self.call("init")
        self.assertFalse((self.root / ".github").exists())
        self.assertEqual(ci.read_text(),"include: [local.yml]")
        lint = self.root / ".gitlab/proveit.yml"
        self.assertIn("merge_request_event",lint.read_text())
        self.assertIn("git --version", lint.read_text())
        self.assertNotIn("python:3.12-slim", lint.read_text())
        self.call("sync","--check",tool=self.copy,ok=False)
        ci.write_text('include:\n  - local: "/.gitlab/proveit.yml"\n')
        self.call("sync","--check",tool=self.copy)

    def test_revision(self):
        self.call("feature", "--title", "Room")
        spec = self.root / "docs/specs/F-0001/spec.md"
        spec.write_text(spec.read_text().replace("## Requirements", "## Requirements\nCharge once"))
        self.call("sync", tool=self.copy, ok=False)
        spec.write_text(spec.read_text().replace("revision: 1", "revision: 2"))
        self.call("sync", "--check", tool=self.copy, ok=False)
        self.call("sync", tool=self.copy)
        self.call("sync", "--check", tool=self.copy)
        spec.unlink()
        self.call("sync", tool=self.copy, ok=False)

    def test_local_push(self):
        def git(*args, ok=True):
            p = subprocess.run(["git", "-C", self.root, *args], capture_output=True, text=True)
            self.assertEqual(p.returncode == 0, ok, p.stderr)
            return p.stdout.strip()
        git("init", "-q")
        git("config", "user.name", "Test")
        git("config", "user.email", "test@example.invalid")
        git("config", "commit.gpgsign", "false")
        self.call("init", "--platform", "gitlab")
        git("config", "core.hooksPath", ".githooks")
        with tempfile.TemporaryDirectory() as upstream:
            git("init", "--bare", upstream)
            git("add", ".")
            git("commit", "-qm", "initial")
            git("push", upstream, "HEAD:refs/heads/demo")
            git("remote", "add", "upstream", upstream)
            git("update-ref", "refs/remotes/upstream/main", git("rev-parse", "HEAD"))
            self.call("feature", "--title", "Register module", tool=self.copy)
            feature = self.root / ".harness/features/F-0001/feature.json"
            record = json.loads(feature.read_bytes())
            record["allowed_paths"] = [".harness/**", "docs/specs/**", "go.mod",
                                       ".agents/skills/implement-feature/SKILL.md"]
            feature.write_text(json.dumps(record))
            (self.root / "go.mod").write_text("module example.org/sample\n")
            git("add", ".")
            git("commit", "-qm", "changed manifest\n\nFeature: F-0001 r1")
            git("push", upstream, "HEAD:refs/heads/demo", ok=False)
            self.call("sync", tool=self.copy)
            playbook = ".agents/skills/implement-feature/SKILL.md"
            self.assertIn("go test", (self.root / playbook).read_text())
            git("add", ".harness", playbook)
            git("commit", "-qm", "refresh\n\nFeature: F-0001 r1")
            git("push", upstream, "HEAD:refs/heads/demo")
            self.assertEqual(git("rev-parse", "HEAD"), git("ls-remote", upstream, "refs/heads/demo").split()[0])

    def test_no_escape(self):
        (self.root / ".github").symlink_to(self.root.parent)
        self.call("init", "--platform", "github", ok=False)
        self.assertFalse(self.copy.exists())


if __name__ == "__main__":
    unittest.main()
