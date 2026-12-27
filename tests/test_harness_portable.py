from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/goalrun-harness/scripts/harness.py"


class Portable(unittest.TestCase):
    def test_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()

            def call(*args, code=0):
                p = subprocess.run([sys.executable, SCRIPT, *args], cwd=root,
                                   capture_output=True, timeout=20)
                self.assertEqual(p.returncode, code, p.stderr + p.stdout)
                return p.stderr

            call("init", "--platform", "github")
            call("feature", "--title", "Proof")
            call("sync", "--check")
            note = root / ".harness/features/F-0001/evidence/r1/proof.md"
            note.parent.mkdir()
            note.write_bytes(b"result")
            call("sync", "--check", code=1)
            call("sync")
            index = root / ".harness/index.json"
            before = index.read_bytes()
            note.unlink()
            for args in [("sync", "--check"), ("sync",)]:
                self.assertIn(b"r1/proof.md", call(*args, code=2))
                self.assertEqual(index.read_bytes(), before)
            note.write_bytes(b"result")
            with runpy.run_path(str(SCRIPT))["project_lock"](root):
                call("sync", code=2)
            call("sync", "--check")


if __name__ == "__main__":
    unittest.main()
