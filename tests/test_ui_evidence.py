import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1] / ".agents/skills/goalrun-harness/scripts"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")


class Evidence(unittest.TestCase):
    def test_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def run(*args, ok=True):
                out = subprocess.run(args, cwd=root, capture_output=True, text=True)
                self.assertEqual(out.returncode == 0, ok, out.stderr)
            def commit():
                run("git", "add", ".")
                run("git", "-c", "user.name=Trial", "-c", "user.email=test@example.org",
                    "commit", "--allow-empty", "-qm", "trial")
            run("git", "init", "-q")
            run(sys.executable, TOOLS/"harness.py", "setup")
            profile = root/".harness/profile.json"
            data = json.loads(profile.read_bytes())
            ui = data["evidence"]["ui"]
            ui.update(argv=[sys.executable, "render.py"], screens=["sample.png"], baseline_dir="approved")
            profile.write_text(json.dumps(data))
            (root/"render.py").write_text("import sys,shutil;shutil.copy('fixture.png',sys.argv[1]+'/sample.png')")
            (root/"fixture.png").write_bytes(PNG)
            (root/"approved").mkdir()
            (root/"approved/sample.png").write_bytes(PNG)
            commit()
            tool = [sys.executable, "-I", ".harness/tools/ui_evidence.py"]
            run(*tool)
            run(*tool, "--check")
            store = root/".git/ui-evidence"
            img = store/json.loads((store/"current.json").read_text())["folder"]/"sample.png"
            img.write_bytes(PNG+b"bad")
            run(*tool, "--check", ok=False)
            img.unlink()
            run(*tool, "--check", ok=False)
            run(*tool)
            commit()
            run(*tool, "--check", ok=False)
            (root/"approved/sample.png").write_bytes(b"different")
            commit()
            run(*tool, ok=False)
            data["evidence"]["ui"]["timeout"] = 1
            profile.write_text(json.dumps(data))
            child = 'import time; time.sleep(1.5); open("leak","w").close()'
            (root/"render.py").write_text(f'import sys,time,subprocess; subprocess.Popen([sys.executable,"-c",{child!r}]); time.sleep(8)')
            commit()
            run(*tool, ok=False)
            import time
            time.sleep(1)
            self.assertFalse((root/"leak").exists())


if __name__ == "__main__":
    unittest.main()
