import os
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

            def call(*args, code=0, env=None):
                p = subprocess.run([sys.executable, SCRIPT, *args], cwd=root, env=env,
                                   capture_output=True, timeout=20)
                self.assertEqual(p.returncode, code, p.stderr + p.stdout)
                return p.stderr

            (root / "manifest.json").write_bytes(b'{"manifest_version":3}')
            (root / "tests").mkdir()
            (root / "tests/sample.test.js").touch()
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
            self.assertIn(b'"tests/sample.test.js"', before)
            note.unlink()
            for args in [("sync", "--check"), ("sync",)]:
                self.assertIn(b"r1/proof.md", call(*args, code=2))
                self.assertEqual(index.read_bytes(), before)
            note.write_bytes(b"result")
            with runpy.run_path(str(SCRIPT))["project_lock"](root):
                with tempfile.TemporaryDirectory() as other:
                    env = dict(os.environ, TMP=other, TEMP=other, TMPDIR=other)
                    call("sync", code=2, env=env)
            call("sync", "--check")


if __name__ == "__main__":
    unittest.main()
