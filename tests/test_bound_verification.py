import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HARNESS = Path(__file__).resolve().parents[1] / ".agents/skills/goalrun-harness"


class BoundVerification(unittest.TestCase):
    def test_bound_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / ".claude/skills/browser-check/SKILL.md"
            source.parent.mkdir(parents=True)
            source.write_text("Inspect screenshots.\n")
            bindings = root / ".harness/bindings.json"
            bindings.parent.mkdir()
            bindings.write_text(json.dumps({"skills": {"verify-feature": "browser-check"}}))
            cli = [sys.executable, str(HARNESS / "scripts/harness.py")]
            subprocess.run(cli + ["setup"], cwd=root, check=True, stdout=subprocess.PIPE)
            workflow = (root / ".harness/workflow.md").read_text()
            self.assertLess(workflow.index("Prepare the scoped commit"), workflow.index("Run verify-feature"))
            self.assertLess(workflow.index("Run verify-feature"), workflow.index("Run review-code"))
            body = source.read_text()
            self.assertTrue(body.startswith("Inspect screenshots."))
            for term in ("HEAD", "proof_stale", "whole_ledger_verified", "./scripts/harness verify"):
                self.assertIn(term, body)
            subprocess.run(cli + ["sync", "--check"], cwd=root, check=True, stdout=subprocess.PIPE)

    def test_rule_guidance(self):
        for rule in (HARNESS / "assets/rules").glob("*.md"):
            for label in ("When ", "Stop ", "Record ", "For example"):
                self.assertIn(label, rule.read_text(), rule)


if __name__ == "__main__":
    unittest.main()
