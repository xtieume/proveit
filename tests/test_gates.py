"""Exercise the vendored stage runner in independent projects, without a shell."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

RUNNER = Path(__file__).resolve().parents[1] / ".agents/skills/goalrun-harness/scripts/gates.py"


class Gates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="stage test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.script = self.root / ".harness/tools/gates.py"
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(RUNNER, self.script)
        (self.root / "src").mkdir()
        self.config = {
            "gates": {"test": ["app", "mobile", "docs", "policy"], "print": ["app"]},
            "checks": {key: {"argv": [sys.executable, "-c", f"print('{key}')"],
                             "cwd": "src", "timeout": 5, "areas": [key]}
                       for key in ("app", "mobile", "docs")},
            "ci_areas": {"always": [".harness/**"], "app": ["src/**"],
                         "mobile": ["mobile/"], "docs": ["docs/*.md"], "api": ["api/*"]},
            "dependencies": {"api": ["app"], "app": ["mobile"], "mobile": ["app"]},
            "release": {"version": "print"},
        }
        self.config["checks"]["policy"] = {"argv": [sys.executable, "-c", "print('policy')"],
                                            "cwd": ".", "timeout": 5}

    def cli(self, *args, code=0):
        (self.root / ".harness/profile.json").write_text(json.dumps(self.config), encoding="utf8")
        proc = subprocess.run([sys.executable, "-I", self.script, *args],
                              cwd=self.root, text=True, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, code, proc)
        return proc.stdout

    def test_plan_and_execute(self):
        self.assertEqual(json.loads(self.cli("test", "--changed", "api/v1", "--plan")),
                         ["app", "mobile", "policy"])
        self.assertEqual(self.cli("test", "--changed", r"docs\readme.md"), "docs\npolicy\n")
        for path in (".harness/profile.json", "unknown/path"):
            self.assertEqual(json.loads(self.cli("test", "--changed", "docs/a.md", path, "--plan")),
                             self.config["gates"]["test"])

    def test_profile_controls_argv_and_status(self):
        self.assertEqual(self.cli("version"), "app\n")
        self.config["checks"]["app"]["argv"] = [
            sys.executable, "-c", "import sys,os; print(os.path.basename(os.getcwd()), sys.argv[1]); sys.exit(7)"]
        self.assertEqual(self.cli("version", "--args", "hello world", code=7), "src hello world\n")
        self.assertEqual(self.cli("test", "--args", "arg", code=2), "")

    def test_invalid_before_any_command(self):
        for ids in ([], ["app", "missing"]):
            self.config["gates"]["invalid"] = ids
            self.assertEqual(self.cli("invalid", code=2), "")
        self.assertEqual(self.cli("unknown", code=2), "")
        self.config["checks"]["docs"]["cwd"] = ".."
        self.assertEqual(self.cli("test", code=2), "")
        self.config["checks"]["docs"]["cwd"] = "."
        self.config["checks"]["docs"]["timeout"] = 0
        self.assertEqual(self.cli("test", code=2), "")

    @unittest.skipUnless(shutil.which("sh"), "POSIX adapter")
    def test_delivery_sync_can_block_verification(self):
        (self.root / ".harness/verify.sh").write_text("echo verified\n")
        (self.script.parent / "harness.py").write_text("raise SystemExit(1)\n")
        self.config["verification"] = {"adapter": ".harness/verify.sh"}
        self.config["automation"] = {"sync_before_delivery": True}
        self.assertEqual(json.loads(self.cli("verify", "--plan")), ["harness-sync", "verify"])
        self.assertEqual(self.cli("verify", code=1), "")
        self.config["automation"]["sync_before_delivery"] = False
        self.assertEqual(self.cli("verify"), "verified\n")

    def test_verifier(self):
        self.cli("verify", code=2)
        adapter = self.root / ".harness/verify.sh"
        adapter.write_bytes(b"echo verified\n")
        self.config["verification"] = {"adapter": ".harness/verify.sh"}
        self.assertEqual(json.loads(self.cli("verify", "--plan")), ["verify"])
        if shutil.which("sh"):
            self.assertEqual(self.cli("verify"), "verified\n")


if __name__ == "__main__":
    unittest.main()
