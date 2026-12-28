"""Smoke tests for a copy of the starter, including dotfiles and its offline CI entry point."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / "templates/proveit"
SKILL = ROOT / ".agents/skills/goalrun-harness"


class Starter(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = shutil.copytree(STARTER, Path(tmp.name) / "my project")
        self.command = self.project / "scripts/harness"

    def invoke(self, *args, installed=False, success=True):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.project.parent)}
        if installed:
            env["HARNESS_HOME"] = str(SKILL)
        result = subprocess.run([self.command, *args], cwd=self.project.parent, env=env,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)

    def test_new_project(self):
        self.invoke("check", success=False)
        self.assertFalse((self.project / ".harness/index.json").exists())
        self.invoke("init", installed=True)
        self.invoke("check")
        self.invoke("feature", "--title", "Reserve a seat", "--id", "F-0001")
        spec = self.project / "docs/specs/F-0001/spec.md"
        self.assertIn("Reserve a seat", spec.read_text())
        before = {p: p.read_bytes() for p in self.project.rglob("*") if p.is_file()}
        self.invoke("sync")
        self.invoke("check")
        self.assertEqual(before, {p: p.read_bytes() for p in self.project.rglob("*") if p.is_file()})
        (self.project / "go.mod").write_text("module example.com/demo\n\ngo 1.22\n")
        self.invoke("check", success=False)
        self.invoke("sync")
        self.invoke("check")
        self.assertEqual(before[spec], spec.read_bytes())

    def test_swap_verifier(self):
        self.invoke("init", installed=True)
        stable = [self.project / name for name in ("AGENTS.md", ".github/PULL_REQUEST_TEMPLATE.md",
                  ".github/workflows/harness.yml", "scripts/harness", ".harness/index.json")]
        before = [p.read_bytes() for p in stable]
        for data in before:
            self.assertNotIn(b"goalrun", data.lower())
        adapter = self.project / ".harness/verify.sh"
        adapter.write_text('exec python3 -B -m unittest discover -s cases\n')
        skill = self.project / ".agents/skills/implement-feature/SKILL.md"
        self.assertIn("GOALRUN_TOKEN", skill.read_text())
        self.invoke("lint", success=False)
        self.invoke("sync")
        self.assertNotIn("GOALRUN_TOKEN", skill.read_text())
        self.assertNotEqual(before[-1], stable[-1].read_bytes())
        before[-1] = stable[-1].read_bytes()  # regenerated skill hashes
        cases = self.project / "cases"
        cases.mkdir()
        case = cases / "test_price.py"
        case.write_text("import unittest\nclass Price(unittest.TestCase):\n def test_price(self): self.assertEqual(100, 200)\n")
        self.invoke("verify", success=False)
        case.write_text(case.read_text().replace("200", "100"))
        self.invoke("verify")
        self.invoke("sync", installed=True)
        self.invoke("lint")
        self.assertEqual(before, [p.read_bytes() for p in stable])
        self.assertIn("unittest", adapter.read_text())

    def test_preserve_existing_tools(self):
        tool = self.project / ".harness/tools/harness.py"
        tool.parent.mkdir(parents=True, exist_ok=True)
        tool.write_text("# locally edited\n")
        self.invoke("init", installed=True, success=False)
        self.assertEqual(tool.read_text(), "# locally edited\n")

    def test_review_contract(self):
        expected = ["Scope", "Summary", "Background and purpose", "Changes by component",
                    "Related issues", "Feature and revision", "Verification", "Acceptance criteria",
                    "Verification evidence", "Human review required", "Screenshots and Evidence",
                    "Implementation decisions", "Review focus", "Rollout and recovery", "Checklist"]
        for base in (ROOT, self.project, SKILL / "assets/gitlab"):
            path = base / (".gitlab/merge_request_templates/Default.md" if base.name == "gitlab"
                           else ".github/PULL_REQUEST_TEMPLATE.md")
            body = path.read_text()
            self.assertEqual([line[3:] for line in body.splitlines() if line.startswith("## ")], expected)
            self.assertNotRegex(body.lower(), r"goalrun|whole_ledger|proof_stale|--verify")
            self.assertIn("| Requirement |", body)
            self.assertGreaterEqual(body.split("## Checklist")[1].count("- [ ]"), 7)

    def test_github_files(self):
        for repo in (ROOT, self.project):
            self.assertIn("Evidence", (repo / ".github/PULL_REQUEST_TEMPLATE.md").read_text())
            self.assertIn("Acceptance", (repo / ".github/ISSUE_TEMPLATE/feature.yml").read_text())
        workflow = (self.project / ".github/workflows/harness.yml").read_text()
        self.assertIn("run: python3 -I .harness/tools/harness.py sync --check --root .", workflow)
        self.assertNotIn("pull_request_target", workflow)


if __name__ == "__main__":
    unittest.main()
