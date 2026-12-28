"""From an empty directory to a proven requirement, with no installed dependencies."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILLS = Path(__file__).resolve().parents[1] / ".agents/skills"
ENGINE = SKILLS / "goalrun/scripts/goalrun.py"
INIT = SKILLS / "goalrun-harness/scripts/harness.py"


class FeatureProof(unittest.TestCase):
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def run(*argv, code=0, env=None):
                proc = subprocess.run(argv, cwd=root, env=env, capture_output=True, text=True, timeout=45)
                self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
                return proc.stdout

            run(sys.executable, INIT, "init", "--platform", "gitlab")
            launcher = "./scripts/harness"
            run(launcher, "feature", "--title", "Reject over-allocation")
            spec = root / "docs/specs/F-0001/spec.md"
            spec.write_text(spec.read_text().replace("revision: 1", "revision: 2").replace(
                "REQ-0001-01 | |", "REQ-0001-01 | Reject orders above stock |"))
            run(launcher, "lint", code=1)
            run(launcher, "sync")
            run(launcher, "lint")
            source = root / "stock.py"
            original = "def accept(n, stock): return n <= stock\n"
            source.write_text(original)
            (root / "check_stock.py").write_text(
                "from stock import accept\nassert accept(2, 2) and not accept(3, 2)\n")
            run(sys.executable, ENGINE, "init", "inventory", "--goal", "Reject excess orders",
                "--spec", str(spec.relative_to(root)))
            token = json.loads(run(sys.executable, ENGINE, "resume", "inventory",
                                   "--owner", "smoke"))["token"]
            store = root / ".testcases/runs/inventory"
            (store / "goalrun/reqs.txt").write_text("REQ-0001-01: Reject excess orders\n")
            (store / "testcase/testcases.md").write_text(
                "| ID | Req | Category | Test Case | Preconditions | Steps | Expected Result | "
                "Distinguishes from | Priority | Automatable |\n"
                "|---|---|---|---|---|---|---|---|---|---|\n"
                "| TC-STOCK-001 | REQ-0001-01 | Boundary | Order | Two units | Order 2 then try 3 "
                "| Accept 2 and reject 3 | Off by one | P0 | Y |\n")
            (store / "goalrun/ledger.tsv").write_text(
                "REQ-0001-01\tReject excess orders\tpython3 -B check_stock.py\t-\t"
                "stock.py :: n <= stock :: n < stock\n")
            with tempfile.TemporaryDirectory() as alternate:
                wrong = Path(alternate) / "goalrun.py"
                wrong.write_text("from pathlib import Path; Path('wrong-engine').touch()")
                result = subprocess.run(["sh", ".harness/verify.sh"], cwd=root, capture_output=True,
                                        env=dict(os.environ, GOALRUN=str(wrong), GOALRUN_RUN="inventory",
                                                 GOALRUN_TOKEN=token))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"differs from pinned scripts", result.stderr)
                self.assertFalse((root / "wrong-engine").exists())
            out = run(launcher, "verify", env=dict(os.environ, GOALRUN=str(ENGINE), GOALRUN_RUN="inventory", GOALRUN_TOKEN=token))
            self.assertIn("DONE", out)
            self.assertIn("VERIFIED", out)
            self.assertEqual(source.read_text(), original)


if __name__ == "__main__":
    unittest.main()
