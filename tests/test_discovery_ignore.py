import json
import subprocess
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

discover = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                              ".agents/skills/goalrun-harness/scripts/harness.py"))["discover"]


class DiscoveryIgnore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def put(self, name, body=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)

    def scan(self, patterns):
        return discover(self.root, json.dumps({
            "discovery_ignore": patterns,
            "checks": {"explicit": {"cwd": "demo"}},
        }).encode())

    def test_prunes_before_descent_and_keeps_explicit_check(self):
        for folder in ("cache", "build", "node_modules", "venv", ".venv", ".cache", "coverage",
                       "demo", "generated", "apps/api/generated"):
            self.put(folder + "/package.json", "malformed")
        self.put("apps/api/go.mod")
        result = self.scan(["demo/", "**/generated/**"])
        self.assertEqual([m["cwd"] for m in result["modules"]], ["apps/api"])
        self.assertEqual(result["runners"], [
            {"ref": "checks.explicit", "cwd": "demo", "status": "candidate"}])

    def test_file_filters_include_manager_lookup_and_extension_tests(self):
        self.put("package.json", "malformed")
        self.put("yarn.lock")
        self.put("app/package.json", '{"scripts":{"test":"ok"}}')
        self.put("manifest.json", '{"manifest_version":3}')
        self.put("tests/a.test.js")
        self.put("tests/b.test.js")
        result = self.scan(["package.json", "*.lock", "tests/a.*"])
        self.assertEqual(set(result["inputs"]), {".harness/profile.json", "app/package.json", "manifest.json"})
        self.assertEqual([m["fallback_argv"] for m in result["modules"]],
                         [[["node", "--test", "tests/b.test.js"]], [["npm", "run", "test"]]])
        with patch.object(Path, "glob", side_effect=AssertionError("entered ignored tests")):
            self.assertFalse(self.scan(["package.json", "tests/**"])["modules"][0]["fallback_argv"])

    def test_git_and_private_filters(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.put(".gitignore", "scratch/\ntracked/\n")
        for name in ["scratch", "tracked", "demo", "app"]:
            self.put(name + "/go.mod")
        subprocess.run(["git", "add", "-f", "tracked/go.mod"], cwd=self.root, check=True)
        self.assertEqual([m["cwd"] for m in self.scan(["demo/"])["modules"]], ["app", "tracked"])

    def test_include_migration(self):
        import sys
        script = Path(__file__).resolve().parents[1] / ".agents/skills/goalrun-harness/scripts/harness.py"
        self.put(".goalrun-include", "# inputs\n/build/\nschema.json\n")
        for _ in range(2):
            subprocess.run([sys.executable, script, "setup"], cwd=self.root, check=True, capture_output=True)
        self.assertFalse((self.root / ".goalrun-include").exists())
        self.assertEqual((self.root / ".goalrunignore").read_text(),
                         "# inputs\n!/build/\n!/build/**\n!schema.json\n!schema.json/**\n")

    def test_invalid_patterns(self):
        for patterns in ("demo", [1], [""], ["../outside"], ["/tmp"], ["C:/absolute"]):
            with self.subTest(patterns=patterns), self.assertRaisesRegex(ValueError, "discovery_ignore"):
                self.scan(patterns)


if __name__ == "__main__":
    unittest.main()
