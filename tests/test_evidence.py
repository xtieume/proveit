from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/goalrun-harness/scripts/evidence.py"


class Evidence(unittest.TestCase):
    def test_windows_safe_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            old = folder / "925050b.md"
            old.write_bytes(b"proof\r\n")
            def call(day, commit, *options, ok=True):
                p = subprocess.run([sys.executable, SCRIPT, folder, day, commit, *options],
                                   text=True, capture_output=True)
                self.assertEqual(p.returncode == 0, ok, p.stderr)
            call("2026-12-27", "925050b", "--rename")
            self.assertFalse(old.exists())
            self.assertEqual((folder / "01_2026-12-27_925050b.md").read_bytes(), b"proof\r\n")
            (folder / "02_2026-12-27_925050B.MD").write_text("prior")
            call("2026-12-27", "925050B")
            self.assertTrue((folder / "03_2026-12-27_925050b.md").exists())
            for day, sha in [("2026-02-30","925050b"), ("2026:12:27","925050b"),
                             ("2026-12-27","CON"), ("2026-12-27","../file")]:
                call(day, sha, ok=False)
            self.assertEqual(len(list(folder.iterdir())), 3)


if __name__ == "__main__":
    unittest.main()
