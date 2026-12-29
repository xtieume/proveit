import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

_spec = importlib.util.spec_from_file_location("harness", Path(__file__).with_name("harness.py"))
harness = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(harness)


class HarnessTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.profile = self.root / ".harness/index.json"
        self.specs = self.root / "docs/specs"

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(Path(__file__).with_name("harness.py")),
                                 *args, "--root", str(self.root)], capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def put(self, path, data=""):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(data)
        return dest

    def test_foreign_harness_coexists(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        owned = {
            ".harness/profile.json": '{"schema":1,"gates":[{"id":"unit"}]}',
            "scripts/harness/native": "native launcher",
            ".claude/skills/implement-feature/SKILL.md": "native implementation",
            ".agents/rules/local.md": "native rule",
            ".github/PULL_REQUEST_TEMPLATE.md": "native review",
            ".github/workflows/harness.yml": "native CI",
            ".git/hooks/pre-push": "native hook",
            "docs/specs/F-0001.md": "native specification",
        }
        for path, raw in owned.items():
            self.put(path, raw)
        self.assertIn("project's existing spec", self.cli("feature", "--title", "Example", code=2))
        self.assertFalse((self.root / ".harness/proveit").exists())
        output = self.cli("setup")
        self.assertIn("agent follow-up:", output)
        self.assertIn("no_tests", output)
        for path, raw in owned.items():
            self.assertEqual((self.root / path).read_text(), raw)
        self.assertEqual(subprocess.check_output(["git", "status", "--porcelain", "-uall"], cwd=self.root,
                                                 text=True).count("?? .git"), 2)     # The two owned .github files.
        self.assertEqual(len(list((self.root / ".claude").rglob("*.md"))), 1)
        self.assertFalse((self.root / ".github/workflows/description.yml").exists())
        self.assertFalse((self.root / "docs/specs/_template.md").exists())
        guide = (self.root / ".harness/proveit/workflow.md").read_text()
        self.assertIn("../../.claude/skills/implement-feature/SKILL.md", guide)
        self.assertIn("maintain-harness", guide)
        self.cli("sync", "--check")
        self.cli("sync", "--check")
        result = subprocess.run(["sh", ".harness/proveit/harness", "verify"], cwd=self.root,
                                capture_output=True, text=True)
        self.assertIn("Set GOALRUN to the installed goalrun.py path", result.stderr)
        self.assertIn(".harness/proveit/tools/policy.py",
                      (self.root / ".harness/proveit/verify.sh").read_text())

    def test_long_entry_file_does_not_block_setup(self):
        self.put("AGENTS.md", "Line\n" * 300)
        self.cli("setup")
        limits = json.loads((self.root / ".harness/profile.json").read_bytes())["entry_limits"]
        self.assertEqual(limits, {"AGENTS.md": 300, "CLAUDE.md": 200})
        self.put("AGENTS.md", "Line\n" * 301)
        self.assertIn("AGENTS.md: 301 lines exceeds limit 300", self.cli("sync", code=2))

    def test_directory_launcher_with_proveit_profile(self):
        self.put("scripts/harness/native")
        self.put(".harness/profile.json", '{"schema":1,"checks":{},"discovery":"auto"}')
        self.assertIn("./.harness/harness", self.cli("setup"))
        self.assertFalse((self.root / ".harness/proveit").exists())
        self.cli("sync", "--check")
        launcher = self.root / ".harness/harness"
        subprocess.run(["sh", str(launcher), "sync", "--check"], cwd=self.root, check=True)
        self.assertIn("./.harness/harness sync", (self.root / "AGENTS.md").read_text())
        profile = json.loads((self.root / ".harness/profile.json").read_bytes())
        self.assertIn(".harness/harness", profile["guard"]["protected_files"])

    def test_malformed_proveit_profile_does_not_switch_namespace(self):
        self.put(".harness/profile.json", '{"schema":2,"checks":{},"gates":[],"discovery":"auto"}')
        self.assertIn("profile.gates: expected object", self.cli("setup", code=2))
        self.assertFalse((self.root / ".harness/proveit").exists())
        self.assertFalse((self.root / ".gitignore").exists())

    def test_many_project_instructions_coexist(self):
        for number in range(12):
            self.put(f".claude/rules/rule-{number}.md", f"rule {number}")
        for number in range(7):
            self.put(f".agents/skills/skill-{number}/SKILL.md", f"skill {number}")
        regular = self.root / ".harness/profile.json"
        self.assertEqual(harness.profile_path_for(self.root), regular)
        self.put(".agents/rules/extra.md", "extra")
        before = {path: path.read_bytes() for path in self.root.rglob("*.md")}
        self.put(".harness/index.json", "{}")
        self.assertEqual(harness.profile_path_for(self.root), regular)
        (self.root / ".harness/index.json").unlink()
        self.cli("setup")
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        self.assertFalse(regular.exists())
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertNotIn("../profile.json", (self.root / ".harness/proveit/workflow.md").read_text())
        for path in list(before)[:5]:
            path.unlink()                        # The installed mode stays when the count drops.
        self.cli("sync")
        self.cli("sync", "--check")

    def test_generated_or_linked_instructions_are_not_counted(self):
        self.cli("setup")
        shutil.rmtree(self.root / ".harness")
        self.put(".agents/rules/extra.md", "extra")
        self.cli("setup")
        self.assertFalse((self.root / ".harness/proveit").exists())

    @unittest.skipIf(os.name == "nt", "symlinks")
    def test_linked_skills_count_once(self):
        for number in range(10):
            self.put(f".agents/skills/skill-{number}/SKILL.md", f"skill {number}")
        (self.root / ".claude").mkdir()
        (self.root / ".claude/skills").symlink_to("../.agents/skills")
        self.assertEqual(harness.profile_path_for(self.root), self.root / ".harness/profile.json")

    def test_project_file_named_like_the_fallback_launcher(self):
        self.put(".harness/harness", "native")
        self.cli("setup")
        self.assertIn("./scripts/harness", (self.root / "AGENTS.md").read_text())
        self.assertEqual((self.root / ".harness/harness").read_text(), "native")

    def test_both_launcher_paths_taken(self):
        self.put(".harness/harness", "native")
        self.put("scripts/harness/native")
        self.assertIn("both belong to the project", self.cli("setup", code=2))
        self.assertFalse((self.root / "AGENTS.md").exists())

    def test_ci_can_run_the_gate_through_the_installed_launcher(self):
        self.put(".harness/profile.json", '{"gates": [{"id": "unit"}]}')
        self.put("scripts/harness", "native")
        self.cli("setup")
        path = self.root / ".harness/proveit/profile.json"
        profile = json.loads(path.read_text())
        profile["checks"]["unit"] = {"cwd": ".", "argv": ["true"], "timeout": 60}
        profile["gates"]["test"] = ["unit"]
        path.write_text(json.dumps(profile))
        self.cli("sync")
        for command, blocked in (("./scripts/harness gate test", True),
                                 ("./.harness/proveit/harness gate lint", True),
                                 ("./.harness/proveit/harness gate test --plan", True),
                                 ("./.harness/proveit/harness gate test", False)):
            self.put(".github/workflows/ci.yml", f"jobs:\n  t:\n    steps:\n      - run: {command}\n")
            blockers, _ = harness.completion_report(self.root)
            self.assertEqual(any(b.startswith("no_ci_test") for b in blockers), blocked, command)

    def test_rules_and_skills_with_the_same_name_both_count(self):
        for number in range(10):
            self.put(f".agents/rules/project-{number}.md", "rule")
            self.put(f".agents/skills/project-{number}/SKILL.md", "skill")
        self.assertEqual(harness.profile_path_for(self.root), self.root / ".harness/proveit/profile.json")

    def test_auto_profile_without_checks_and_unrelated_index(self):
        self.put(".harness/profile.json", '{"schema": 1, "discovery": "auto"}')
        self.cli("setup", "--check", code=1)
        self.put(".harness/index.json", "[]")
        self.assertIn("belongs to another tool", self.cli("setup", code=2))

    def test_many_project_instructions_can_opt_into_integration(self):
        for number in range(20):
            self.put(f".claude/rules/rule-{number}.md", f"rule {number}")
        self.put(".harness/profile.json", '{"schema":1,"checks":{},"discovery":"auto"}')
        self.put("CLAUDE.md", "Line\n" * 300)
        self.cli("setup")
        self.assertFalse((self.root / ".harness/proveit").exists())

    def test_native_profile_detection(self):
        locate = harness.profile_path_for
        native = [{"gates": [{"id": "unit"}]}, {"gates": {"unit": {"argv": ["make"]}}},
                  {"gates": []}, {"checks": [{"run": "make"}]}, {"gates": {"test": ["make test"]}},
                  {"schema": 1, "name": "acme", "commands": {"test": "make"}}, {"version": 1, "stages": ["test"]},
                  {"schema": 1, "verification": {"runners": {}}, "gates": [{"id": "unit"}]},
                  {"checks": {"unit": {"cmd": "make"}}}, {"checks": {"unit": {"cmd": "make", "cwd": "."}}, "gates": [{"id": "a"}]}]
        ours = [{}, {"gates": {"test": ["unit"]}}, {"schema": 1, "verification": {"runners": {}}}, {"schema": 1, "entry_limits": {}},
                {"schema": 1, "checks": {"unit": {"argv": ["make"]}}, "gates": {"test": ["unit"]}},
                {"checks": {"unit": {"cwd": "."}}}, {"checks": {}, "discovery": "auto"},
                {"verification": {"runners": {"unit tests": {"argv": ["make"]}}}, "gates": {"test": ["unit tests"]}}]
        broken = [{"checks": {}, "gates": []}, {"discovery": "auto", "gates": []}, {"packages": {}, "gates": []}]
        for profile in native:
            self.put(".harness/profile.json", json.dumps(profile))
            self.assertEqual(locate(self.root), self.root / ".harness/proveit/profile.json", profile)
        for profile in ours:
            self.put(".harness/profile.json", json.dumps(profile))
            self.assertEqual(locate(self.root), self.root / ".harness/profile.json", profile)
        for profile in broken:
            self.put(".harness/profile.json", json.dumps(profile))
            with self.assertRaisesRegex(ValueError, "profile.gates"):
                locate(self.root)
        self.put(".harness/index.json", '{"generated_sha256": "x"}')
        self.put(".harness/profile.json", '{"gates": []}')
        with self.assertRaisesRegex(ValueError, "profile.gates"):
            locate(self.root)

    def test_publish_failure_restores_original_files(self):
        ignore = self.put(".gitignore", "unrelated\n")
        original_publish = harness.publish

        def fail_on_index(path, raw):
            if path == self.profile:
                raise OSError("simulated disk failure")
            original_publish(path, raw)

        args = harness.argparse.Namespace(action="init", check=False, platform=None)
        with patch.object(harness, "publish", fail_on_index):
            with self.assertRaisesRegex(OSError, "simulated disk failure"):
                harness.reconcile(self.root, args)
        self.assertEqual(ignore.read_text(), "unrelated\n")
        self.assertFalse((self.root / ".harness").exists())
        self.assertEqual(list(self.root.iterdir()), [ignore])

    @unittest.skipIf(sys.platform == "win32", "POSIX executable bits")
    def test_preserve_disabled_and_configured_hooks(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.cli("setup")
        hook = self.root / ".git/hooks/pre-push"
        data = hook.read_bytes().replace(b"\n", b"\r\n")
        hook.write_bytes(data)
        hook.chmod(0o644)
        self.cli("setup")
        self.assertEqual(hook.read_bytes(), data)
        self.assertEqual(hook.stat().st_mode & 0o777, 0o644)
        hook.chmod(0o755)
        self.cli("setup")
        self.assertNotIn(b"\r", hook.read_bytes())
        with tempfile.TemporaryDirectory() as shared:
            subprocess.run(["git", "config", "core.hooksPath", shared], cwd=self.root, check=True)
            target = Path(shared) / "pre-push"
            target.write_bytes(data)
            target.chmod(0o755)
            self.cli("setup")
            self.assertEqual(target.read_bytes(), data)

    def test_instruction_policy(self):
        entry = self.put("AGENTS.md", "First\nSecond\nThird\n")
        self.cli("setup")
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        data["entry_limits"] = {"AGENTS.md": 2}
        data["skill_lint"]["enabled"] = True
        profile.write_text(json.dumps(data))
        self.assertIn("AGENTS.md: 3 lines exceeds limit 2", self.cli("sync", "--check", code=2))
        entry.write_text("First\nSecond\n")
        skill = self.put(".agents/skills/custom/SKILL.md",
                         "---\nname: wrong\ndescription: Valid.\n---\n[Guide](guide.md)\n")
        self.assertIn("expected matching name", self.cli("sync", code=2))
        skill.write_bytes(skill.read_text().replace("wrong", "custom").replace("\n", "\r\n").encode())
        self.assertIn("broken local link", self.cli("sync", code=2))
        self.put(".agents/skills/custom/guide.md", "Local guide.\n")
        for invalid in (">", "[]", "# Comment only"):
            self.put(".agents/skills/custom/SKILL.md",
                     f"---\nname: custom # Valid comment\ndescription: {invalid}\n---\nGuide.\n")
            self.assertIn("expected matching name", self.cli("sync", code=2))
        self.put(".agents/skills/custom/SKILL.md",
                 "---\nname: custom # Valid comment\ndescription: Valid.\n---\n[Guide][guide]\n\n[guide]:\nmissing.md\n")
        self.assertIn("broken local link", self.cli("sync", code=2))
        skill.write_text(skill.read_text().replace("missing.md", "guide.md"))
        self.cli("sync")
        self.cli("sync", "--check")

    @unittest.skipIf(sys.platform == "win32", "POSIX hook execution")
    def test_upgrade_stock_delivery_hook(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.cli("setup")
        source = self.root / ".githooks/pre-push"
        hook = self.root / ".git/hooks/pre-push"
        old = source.read_bytes().replace(
            b'exec python3 -I .harness/tools/push.py --delivery -- "$1"',
            b'python3 -I .harness/tools/harness.py sync --check --root .\n'
            b'exec python3 -I .harness/tools/push.py "$1"')
        self.assertNotEqual(source.read_bytes(), old)
        hook.write_bytes(old)
        self.cli("setup")
        self.assertEqual(source.read_bytes(), hook.read_bytes())

    def test_crlf_checkout(self):
        self.put("package.json", '{}\n')
        self.put(".agents/skills/custom/SKILL.md", "# Custom\n")
        self.cli("setup")
        self.cli("feature", "--title", "Portable")
        for path in self.root.rglob("*"):
            if path.is_file():
                path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.cli("sync", "--check")
        self.cli("setup", "--check")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.cli("setup", "--check", code=1)
        self.put(".gitattributes", "*.txt text")
        self.cli("setup")
        for name in ("scripts/harness", ".githooks/pre-push", ".git/hooks/pre-push"):
            self.assertNotIn(b"\r", (self.root / name).read_bytes())
        for name in ("scripts/harness", ".githooks/pre-push"):
            self.assertIn("/" + name + " text eol=lf", (self.root / ".gitattributes").read_text())
        self.assertTrue((self.root / ".gitattributes").read_text().startswith("*.txt text"))
        self.cli("setup", "--check")
        self.put(".githooks/pre-push", "changed\r\n")
        self.assertIn("pre-push", self.cli("sync", "--check", code=2))

    def test_push_tag_and_gate_timeout(self):
        import time
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()
        git("init", "-q")
        git("config", "user.name", "Test")
        git("config", "user.email", "test@example.test")
        remote = self.root / ".git/empty.git"
        git("init", "--bare", "-q", str(remote))
        self.cli("setup")
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        data["gates"]["pre-push"] = []
        profile.write_text(json.dumps(data))
        git("add", ".")
        git("commit", "-qm", "base")
        git("tag", "-a", "demo", "-m", "demo")
        def push(ref):
            sha = git("rev-parse", ref)
            update = f"{ref} {sha} refs/tags/demo {'0' * len(sha)}\n"
            return subprocess.run([sys.executable, str(Path(__file__).with_name("push.py")), str(remote)],
                                  cwd=self.root, input=update, capture_output=True, text=True)
        result = push("refs/tags/demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        child = 'import time; time.sleep(1.5); open("leak", "w").close()'
        parent = f'import subprocess,sys,time; subprocess.Popen([sys.executable,"-c",{child!r}]); time.sleep(10)'
        data["checks"] = {"slow": {"argv": [sys.executable, "-c", parent], "timeout": 1}}
        data["gates"]["pre-push"] = data["gates"]["test"] = ["slow"]
        profile.write_text(json.dumps(data))
        git("commit", "-qam", "slow checks")
        self.assertIn("clean HEAD", push("refs/tags/demo").stderr)
        self.assertIn("timed out", push("HEAD").stderr)
        code = subprocess.call([sys.executable, str(Path(__file__).with_name("gates.py")), "test"], cwd=self.root)
        self.assertEqual(code, 124)
        time.sleep(1)
        self.assertFalse((self.root / "leak").exists())

    @unittest.skipIf(sys.platform == "win32", "POSIX SIGINT")
    def test_interrupt_stops_check_tree(self):
        import signal
        import time
        self.cli("setup")
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        worker = 'import time; open("ready","w").close(); time.sleep(1); open("leak","w").close()'
        check = f'import subprocess,sys; subprocess.call([sys.executable,"-c",{worker!r}])'
        data["checks"] = {"slow": {"argv": [sys.executable, "-c", check], "timeout": 10}}
        data["gates"]["test"] = ["slow"]
        profile.write_text(json.dumps(data))
        with subprocess.Popen([sys.executable, str(Path(__file__).with_name("gates.py")), "test"],
                              cwd=self.root, stderr=subprocess.DEVNULL) as controller:
            deadline = time.monotonic() + 5
            while not (self.root / "ready").exists():
                self.assertIsNone(controller.poll())
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)
            controller.send_signal(signal.SIGINT)
            self.assertIn(controller.wait(timeout=5), (-signal.SIGINT, 130))
        time.sleep(1.1)
        self.assertFalse((self.root / "leak").exists())

    def test_one_request_setup(self):
        subprocess.run(["git", "init", "-q", self.root], check=True)
        self.cli("setup", "--check", code=1)
        self.assertFalse(self.profile.exists())
        self.cli("setup")
        self.assertIn(".testcases/runs/", (self.root / ".gitignore").read_text())
        for name in (".testcases/goalrun.lock", ".testcases/runs/demo/manifest.json"):
            subprocess.run(["git", "check-ignore", "-q", name], cwd=self.root, check=True)
        hook = self.root / ".git/hooks/pre-push"
        self.assertEqual(hook.read_bytes(), (self.root / ".githooks/pre-push").read_bytes())
        hook.write_text("custom")
        self.assertIn("review active pre-push", self.cli("setup"))
        self.assertEqual(hook.read_text(), "custom")
        self.cli("setup", "--check")

    def test_empty_and_repeat(self):
        self.cli("sync", "--check", code=1)
        self.assertEqual(list(self.root.iterdir()), [])
        self.cli("init")
        before = self.profile.stat().st_mtime_ns
        self.cli("sync")
        self.cli("sync", "--check")
        self.assertEqual(before, self.profile.stat().st_mtime_ns)
        self.assertTrue((self.specs / "_template.md").exists())
        self.assertFalse(list(self.specs.glob("F-*")))

    def test_full_lifecycle(self):
        self.put("api/go.mod", "module sample")
        self.put("core/pyproject.toml")
        self.cli("init", "--platform", "both")
        data = json.loads(self.profile.read_bytes())
        self.assertEqual(len(data["workflow"]["rules"]), 9)
        self.assertEqual(set(data["workflow"]["skills"]), {
            "define-feature", "plan-feature", "implement-feature", "write-tests",
            "verify-feature", "review-code", "fix-review", "open-pr", "monitor-ci",
            "release", "maintain-harness"})
        guide = self.root / ".harness/workflow.md"
        for role, entry in data["skills"].items():
            text = (self.root / entry["path"]).read_text()
            for heading in ("Inputs", "Procedure", "Handoff", "On failure"):
                self.assertIn("## " + heading, text)
            self.assertIn(entry["path"], guide.read_text())
        review = (self.root / data["skills"]["review-code"]["path"]).read_text()
        for term in ("code-review-expert", "P0", "P3", "REQUEST_CHANGES", "HEAD SHA"):
            self.assertIn(term, review)
        self.assertIn("core", guide.read_text())
        self.assertIn("api", guide.read_text())
        self.assertIn("15", (self.root / data["skills"]["open-pr"]["path"]).read_text())
        self.cli("sync", "--check")
        guide.write_text("local work")
        self.cli("sync", code=2)
        self.assertEqual(guide.read_text(), "local work")

    def test_verifier_handoff(self):
        self.cli("setup")
        folder = self.root / ".agents/skills"
        create = (folder / "define-feature/SKILL.md").read_text()
        for key in ('init "$GOALRUN_RUN"', 'resume "$GOALRUN_RUN"', 'reqs.txt',
                    'GOALRUN_TOKEN', 'allowed_paths', 'F-0001-r2', 'plan-feature'):
            self.assertIn(key, create)
        verify = (folder / "verify-feature/SKILL.md").read_text()
        for key in ("write-ledger", "--lint-ledger", "whole_ledger_verified", "proof_stale"):
            self.assertIn(key, verify)
        self.cli("sync", "--check")

    def test_standalone_implementation(self):
        self.put("pyproject.toml", '[project]\nname="shop"')
        self.cli("setup")
        path = self.root / ".agents/skills/implement-feature/SKILL.md"
        text = path.read_text()
        for key in ('init "$GOALRUN_RUN"', 'resume "$GOALRUN_RUN"', 'write-ledger',
                    'whole_ledger_verified', 'proof_stale', 'scripts/harness verify',
                    'pytest', 'gh pr create', 'Base branch: main'):
            self.assertIn(key, text)
        self.assertLess(text.index('init "$GOALRUN_RUN"'), text.index("Implement the smallest"))
        self.put(".harness/implementation.md", "Run shop checks before review")
        self.cli("sync")
        self.assertIn("Run shop checks before review", path.read_text())
        self.assertIn('init "$GOALRUN_RUN"', path.read_text())
        self.cli("sync", "--check")
        self.put(".harness/verify.sh", "#!/bin/sh\nexec custom-check\n")
        self.cli("sync")
        self.assertNotIn("GOALRUN_TOKEN", path.read_text())
        self.cli("sync", "--check")

    def test_authored_legacy_role(self):
        path = self.put(".agents/skills/create-feature/SKILL.md", "Keep approval policy")
        self.cli("setup")
        self.assertIn("Keep approval policy", path.read_text())
        data = json.loads(self.profile.read_bytes())
        self.assertEqual(data["workflow"]["skills"]["define-feature"], "create-feature")
        self.cli("sync", "--check")

    def test_template_inventory(self):
        assets = Path(__file__).resolve().parents[1] / "assets"
        self.cli("setup")
        for kind, pattern, count in (("skills", "*/SKILL.md", 11), ("rules", "*.md", 9)):
            files = list((assets / kind).glob(pattern))
            self.assertEqual(len(files), count)
            for source in files:
                target = self.root / ".agents" / source.relative_to(assets)
                self.assertTrue(target.is_file())
                if source.parent.name != "implement-feature":
                    self.assertEqual(source.read_bytes(), target.read_bytes())
        self.cli("sync", "--check")

    def test_feature_names(self):
        self.cli("setup")
        skills = self.root / ".agents/skills"
        self.assertFalse((skills / "create-feature").exists())
        body = (skills / "implement-feature/SKILL.md").read_text()
        self.assertIn("define-feature", body)
        self.assertIn("existing", body)
        self.assertEqual(len(list(skills.glob("*/SKILL.md"))), 11)

    def test_delivery_route(self):
        self.put(".agents/skills/verify-done/SKILL.md", "Keep signed checks")
        self.put(".harness/bindings.json", json.dumps({"skills": {"verify-feature": "verify-done"}}))
        self.cli("setup")
        data = json.loads(self.profile.read_bytes())
        body = (self.root / data["skills"]["implement-feature"]["path"]).read_text()
        self.assertIn("implement, add", body)
        self.assertLess(body.index("write-tests"), body.index("Implement the smallest"))
        for key in ("fix-review", "open-pr", "monitor-ci", "15 sections", "approval"):
            self.assertIn(key, body)
        guide = (self.root / ".harness/workflow.md").read_text()
        self.assertIn("verify-feature: verify-done", guide)
        self.assertIn("Implement the smallest", guide)
        self.cli("sync", "--check")

    def test_bound_implementation(self):
        role = self.put(".claude/skills/build-change/SKILL.md", "Keep local approval")
        self.put(".harness/bindings.json", json.dumps({"skills": {"implement-feature": "build-change"}}))
        self.cli("setup")
        body = role.read_text()
        self.assertTrue(body.startswith("Keep local approval"))
        self.assertLess(body.index("Commit the final tracked files"), body.index("write-ledger"))
        self.assertIn("Compare HEAD with the verified commit", body)
        self.assertIn("monitor-ci", body)
        self.cli("setup")
        self.assertEqual(body, role.read_text())

    def test_existing_workflow(self):
        verify = self.put(".claude/skills/project-check/SKILL.md", "local verification")
        self.put(".claude/rules/custom.md", "project rules")
        self.put(".harness/bindings.json", json.dumps({"skills": {"verify-feature": "project-check"}}))
        self.cli("feature", "--title", "Audit")
        data = json.loads(self.profile.read_bytes())
        self.assertNotIn("verify-feature", data["skills"])
        self.assertIn("project-check", data["features"]["F-0001"]["skills"])
        self.assertTrue(verify.read_text().startswith("local verification"))
        self.assertIn("Role: verify-feature", verify.read_text())
        pr = self.root / ".claude/skills/open-pr/SKILL.md"
        pr.write_text("local procedure")
        self.cli("sync", "--check", code=1)
        self.cli("sync")
        self.cli("sync", "--check")
        self.assertTrue(pr.read_text().startswith("local procedure"))
        verify.unlink()
        self.cli("sync", code=2)
        self.assertFalse(verify.exists())

    def test_sync_agent_blocks(self):
        rule = self.put(".agents/rules/custom.md", "local guidance")
        skill = self.put(".agents/skills/open-pr/SKILL.md", "local steps")
        self.cli("init")
        self.put("api/go.mod", "module example")
        self.cli("sync-agents", "--check", code=1)
        self.assertNotIn("Languages: go", rule.read_text())
        self.cli("sync-agents")
        self.cli("sync-agents", "--check")
        for path in (rule, skill):
            self.assertIn("Languages: go", path.read_text())
            self.assertEqual(path.read_text().count("<!-- harness:begin -->"), 1)
        edited = skill.read_text().replace("Languages: go", "hand edit")
        skill.write_text(edited)
        self.cli("sync-agents", code=2)
        self.assertEqual(skill.read_text(), edited)

    def test_unknown_binding(self):
        self.put(".harness/bindings.json", '{"skills":{"unknown":"other"}}')
        self.cli("init", code=2)
        self.assertFalse(self.profile.exists())

    def test_polyglot_and_drift(self):
        for name in ["api/go.mod", "app/pubspec.yaml", "test/Tests.csproj", "core/pyproject.toml",
                     "node_modules/ignore/go.mod"]:
            self.put(name)
        self.put("web/package.json", '{"devDependencies":{"vitest":"1","@playwright/test":"1"}}')
        self.put("web/pnpm-lock.yaml")
        self.cli("init")
        data = self.profile.read_text()
        for expected in ["go", "dart", "dotnet", "pytest", "pnpm", "vitest", "playwright"]:
            self.assertIn(expected, data)
        self.assertNotIn("ignore", data)
        self.put("api/go.mod", "module x")
        self.cli("sync", "--check", code=1)
        self.cli("sync")
        self.assertNotEqual(self.profile.read_text(), data)

    def test_existing_profiles(self):
        raw = json.dumps({"checks":{"api":{"cwd":"api","argv":["custom"]}},
                          "verification":{"runners":{"xunit":{"cwd":"backend","argv":["dotnet"]}}}})
        local = self.put(".harness/profile.json", raw)
        self.put("api/go.mod")
        self.cli("init")
        data = self.profile.read_text()
        self.assertIn("checks.api", data)
        self.assertIn("verification.runners.xunit", data)
        self.assertIn("missing-directory", data)
        self.assertEqual(local.read_text(), raw)

    def test_generated_profile(self):
        self.cli("init")
        path = self.root / ".harness/profile.json"
        self.assertEqual(json.loads(path.read_bytes())["checks"], {})
        self.put("api/go.mod", "module sample")
        self.cli("sync", "--check", code=1)
        self.cli("sync")
        config = json.loads(path.read_bytes())
        key = next(iter(config["checks"]))
        self.assertEqual(config["checks"][key]["argv"][:2], ["go", "test"])
        config["checks"][key]["argv"] = ["custom"]
        path.write_text(json.dumps(config))
        self.cli("sync")
        self.put("core/pyproject.toml")
        self.cli("sync")
        checks = json.loads(path.read_bytes())["checks"]
        self.assertEqual(checks[key]["argv"], ["custom"])
        config = json.loads(path.read_bytes())
        self.assertEqual(set(config["gates"]["test"]), set(checks))
        config["gates"]["test"] = [key]
        path.write_text(json.dumps(config))
        self.cli("sync")
        self.put("other/go.mod", "module other")
        self.cli("sync")
        self.assertEqual(json.loads(path.read_bytes())["gates"]["test"], [key])
        self.assertTrue(any("pytest" in check["argv"] for check in checks.values()))
        self.cli("sync", "--check")
        path.unlink()
        self.cli("sync", code=2)
        self.assertFalse(path.exists())

    def test_browser_extension(self):
        self.put("manifest.json", '{"manifest_version":3,"name":"Demo"}')
        self.put("tests/messages.test.cjs")
        self.cli("init")
        profile = self.root / ".harness/profile.json"
        check = next(iter(json.loads(profile.read_bytes())["checks"].values()))
        self.assertEqual(check["argv"], ["node", "--test", "tests/messages.test.cjs"])
        self.put("tests/ui.test.cjs")
        self.cli("sync", "--check", code=1)
        self.cli("sync")
        self.assertIn("tests/ui.test.cjs", profile.read_text())

    def test_feature_registry(self):
        self.cli("feature", "--title", "Reserve")
        record = self.root / ".harness/features/F-0001/feature.json"
        data = json.loads(record.read_bytes())
        self.assertEqual(data["acceptance"], ["REQ-0001-01"])
        self.assertEqual(data["behavior"], "Reserve")
        self.assertEqual(data["spec"], "docs/specs/F-0001/spec.md")
        data["behavior"] = "custom"
        record.write_text(json.dumps(data))
        spec = self.root / data["spec"]
        spec.write_text(spec.read_text().replace("revision: 1", "revision: 2")
                        .replace("REQ-0001-01", "REQ-0001-02"))
        self.cli("sync", "--check", code=1)
        self.cli("sync")
        data = json.loads(record.read_bytes())
        self.assertEqual(data["behavior"], "custom")
        self.assertEqual(data["revision"], 2)
        self.assertEqual(data["acceptance"], ["REQ-0001-02"])
        for field, value in (("spec", "../wrong"), ("required_checks", ["missing"]),
                             ("dependencies", ["F-0002"]), ("dependencies", ["F-0001"]),
                             ("acceptance", ["REQ-0001-03"]), ("revision", 3)):
            record.write_text(json.dumps({**data, field: value}))
            self.cli("sync", code=2)
        record.write_text(json.dumps(data))
        self.cli("feature", "--title", "Cancel")
        self.cli("sync", "--check")
        self.put(".harness/features/F-0003/feature.json", "{}")
        self.cli("sync", code=2)

    def test_registry_dependencies_and_front_matter(self):
        self.put(".harness/profile.json", '{"checks":{"api":{"argv":["test"]}}}')
        self.cli("feature", "--title", "Hold")
        self.cli("feature", "--title", "Capture")
        folder = self.root / ".harness/features"
        first = folder / "F-0001/feature.json"
        second = folder / "F-0002/feature.json"
        spec = self.specs / "F-0002/spec.md"
        spec.write_text(spec.read_text().replace("revision: 1", "revision: 2")
                        .replace("required_checks: []", "required_checks: [api]")
                        .replace("allowed_paths: []", "allowed_paths:\n  - src/**")
                        .replace("risk: low", "risk: medium\ndependencies: [F-0001]"))
        self.cli("sync")
        entry = json.loads(second.read_bytes())
        self.assertEqual(entry["allowed_paths"], ["src/**"])
        self.assertEqual(entry["required_checks"], ["api"])
        self.assertEqual(entry["risk"], "medium")
        self.assertEqual(entry["dependencies"], ["F-0001"])
        first.write_text(json.dumps({**json.loads(first.read_bytes()), "dependencies": ["F-0002"]}))
        self.assertIn("cycle", self.cli("sync", code=2))

    def test_instruction_links(self):
        self.cli("feature", "--title", "Inventory")
        item = json.loads(self.profile.read_bytes())["features"]["F-0001"]
        self.assertIn("verify-feature", item["skills"])
        self.assertIn("06-code-review", item["rules"])
        file = self.root / ".harness/features/F-0001/feature.json"
        data = json.loads(file.read_bytes())
        data["skills"] = ["absent"]
        file.write_text(json.dumps(data))
        self.cli("sync", code=2)

    def test_authored_plan(self):
        self.cli("feature", "--title", "Reservation")
        folder = self.root / ".harness/features/F-0001"
        plan = folder / "plan.md"
        self.assertIn("Rollback", plan.read_text())
        plan.write_text("Keep the booking rollback procedure")
        self.cli("sync")
        spec = self.specs / "F-0001/spec.md"
        spec.write_text(spec.read_text().replace("revision: 1", "revision: 2"))
        self.cli("sync")
        self.assertEqual(plan.read_text(), "Keep the booking rollback procedure")
        for name in ("plan.md", "decisions.md", "evidence/README.md"):
            path = folder / name
            data = path.read_bytes()
            path.unlink()
            self.cli("sync", code=2)
            path.write_bytes(data)
        self.cli("sync", "--check")

    def test_feature_bundle(self):
        self.cli("feature", "--title", "Booking")
        folder = self.root / ".harness/features/F-0001"
        spec = self.specs / "F-0001/spec.md"
        for name in ("requirements.md", "testcases.md", "decisions.md", "dependencies.json",
                     "history.md", "evidence/README.md"):
            self.assertTrue((folder / name).is_file(), name)
        (folder / "decisions.md").write_text("Manual decision")
        (folder / "evidence/run.md").write_text("Archived")
        spec.write_text(spec.read_text().replace("revision: 1", "revision: 2")
                        .replace("## Test cases", "## Test cases\n\nCase B"))
        self.cli("sync", "--check", code=1)
        self.cli("sync")
        self.cli("sync", "--check")
        self.assertIn("Case B", (folder / "testcases.md").read_text())
        self.assertNotIn("Case B", (folder / "requirements.md").read_text())
        self.assertEqual((folder / "decisions.md").read_text(), "Manual decision")
        self.assertEqual((folder / "evidence/run.md").read_text(), "Archived")
        self.assertEqual((folder / "history.md").read_text().count("## r2"), 1)
        (folder / "requirements.md").write_text("manual")
        self.cli("sync", code=2)
        self.assertEqual((folder / "requirements.md").read_text(), "manual")

    def test_manual(self):
        self.cli("init")
        self.profile.write_text('{"edited":true}')
        self.cli("sync", code=2)
        self.assertEqual(self.profile.read_text(), '{"edited":true}')

    def test_feature(self):
        old = self.put("docs/specs/F-0001.md", "keep")
        self.cli("feature", "--title", "A new room")
        new = self.specs / "F-0002/spec.md"
        for line in ["revision: 1", "REQ-0002-01", "A new room"]:
            self.assertIn(line, new.read_text())
        self.cli("feature", "--id", "F-0001", "--title", "A", code=2)
        self.assertEqual(old.read_text(), "keep")
        self.put("docs/specs/F-0002.md")
        self.cli("sync", code=2)

    def test_conflicting_locks_no_guess(self):
        self.put("web/package-lock.json")
        self.put("web/pnpm-lock.yaml")
        self.put("web/package.json", '{"scripts":{"test":"exit 0"}}')
        self.cli("sync")
        item = json.loads(self.profile.read_text())["modules"][0]
        self.assertEqual(item["status"], "resolve-package-manager")
        self.assertEqual(item["fallback_argv"], [])

    def test_existing_template_and_feature_check(self):
        src = '---\nid: F-0000\ntitle: "initial"\nrevision: 1\n---\ncustom REQ-0000-01'
        path = self.put("docs/specs/_template.md", src)
        args = ["feature", "--title", 'Room "A"', "--id", "F-0042"]
        self.cli(*args, "--check", code=1)
        draft = self.specs / "F-0042/spec.md"
        self.assertFalse(draft.exists())
        self.cli(*args)
        self.assertIn("custom REQ-0042-01", draft.read_text())
        self.assertEqual(path.read_text(), src)
        self.assertEqual(json.loads(draft.read_text().splitlines()[2][7:]), 'Room "A"')

    def test_invalid_id_and_profile_do_not_publish(self):
        self.cli("feature", "--id", "../unexpected", "--title", "room", code=2)
        self.assertFalse(self.profile.exists())
        self.put(".harness/profile.json", '{"checks":{"unit":{"cwd":"../external"}}}')
        self.cli("init", code=2)
        self.assertFalse(self.profile.exists())

    def test_no_link_writes(self):
        with tempfile.TemporaryDirectory() as other:
            (self.root / "docs").symlink_to(other)
            self.cli("feature", "--title", "A", code=2)
            self.assertEqual(list(Path(other).iterdir()), [])

    def test_workflow_reports_configured_checks_without_module(self):
        self.cli("init")
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        data["checks"] = {"unit": {"cwd": ".", "argv": ["echo", "ok"], "timeout": 60}}
        data["gates"] = {"test": ["unit"]}
        profile.write_text(json.dumps(data))
        self.cli("sync")
        guide = (self.root / ".harness/workflow.md").read_text()
        self.assertNotIn("No module detected. Configure a runner", guide)
        self.assertIn("No module auto-detected", guide)

    def wire_test_gate(self, argv):
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        data["checks"] = {"unit": {"cwd": ".", "argv": argv, "timeout": 60}}
        data["gates"] = {"test": ["unit"]}
        profile.write_text(json.dumps(data))

    def test_status_requires_real_wiring(self):
        self.cli("init")
        # Empty frame: no test gate and the default overview block the run.
        report = self.cli("status", code=2)
        self.assertIn("no_tests", report)
        self.assertIn("generic_overview", report)
        # A declared but unrunnable command is caught too.
        self.wire_test_gate(["definitely-not-a-real-cmd-xyz"])
        self.cli("sync")
        self.assertIn("untested", self.cli("status", code=2))

    def run_gate(self, stage):
        return subprocess.run([sys.executable, str(Path(__file__).with_name("gates.py")), stage],
                              cwd=self.root, capture_output=True, text=True).returncode

    def test_status_blocks_latest_gate_failure(self):
        self.cli("init")
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        for stage in ("test", "lint"):
            data["checks"][stage + "-check"] = {
                "cwd": ".", "argv": [sys.executable, "-c",
                                      f"from pathlib import Path; assert Path('{stage}.ok').exists()"],
                "timeout": 60,
            }
            data["gates"][stage] = [stage + "-check"]
        data["completion"] = {"generic_overview": "fixture", "no_ci_test": "fixture"}
        profile.write_text(json.dumps(data))
        self.cli("sync")
        self.assertEqual(self.run_gate("test"), 1)
        self.put("test.ok")
        self.assertEqual(self.run_gate("test"), 0)
        self.put("lint.ok")
        self.assertEqual(self.run_gate("lint"), 0)
        self.cli("status")
        (self.root / "lint.ok").unlink()
        self.assertEqual(self.run_gate("lint"), 1)
        report = self.cli("status", code=2)
        self.assertIn("failed_gate: lint (lint-check)", report)
        self.assertNotIn("failed_gate: test", report)
        ledger_file = self.root / ".harness/gate-runs.json"
        ledger = json.loads(ledger_file.read_bytes())
        lint_run = ledger["lint-check"]
        del lint_run["last_exit"]
        lint_run["pass"] = lint_run["fail"]
        ledger_file.write_text(json.dumps(ledger))
        self.assertIn("failed_gate: lint (lint-check)", self.cli("status", code=2))
        self.put("lint.ok")
        self.assertEqual(self.run_gate("lint"), 0)
        self.cli("status")
        (self.root / "lint.ok").unlink()
        self.assertEqual(self.run_gate("lint"), 1)
        data["checks"]["lint-check"]["argv"] = [sys.executable, "-c", "pass"]
        profile.write_text(json.dumps(data))
        self.cli("status")  # A failed run of the old command is stale.

    def test_timeout_blocks_status_without_proving_test_failure(self):
        self.cli("init")
        self.wire_test_gate([sys.executable, "-c",
                             "from pathlib import Path; import time; "
                             "time.sleep(10 if Path('slow').exists() else 0)"])
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        data["checks"]["unit"]["timeout"] = 1
        profile.write_text(json.dumps(data))
        self.cli("sync")
        self.assertEqual(self.run_gate("test"), 0)
        self.put("slow")
        self.assertEqual(self.run_gate("test"), 124)
        report = self.cli("status", code=2)
        self.assertIn("failed_gate: test (unit)", report)
        self.assertIn("no_test_run", report)

    def test_ci_gate_plan_is_not_a_test_run(self):
        self.cli("init")
        self.wire_test_gate(["project-test", "--plan"])
        self.cli("sync")
        for command, runs in (
            ("python3 -I .harness/tools/gates.py test --plan", False),
            ("./scripts/harness gate test --plan", False),
            ("sh -c 'python3 -I .harness/tools/gates.py test --plan; echo previewed'", False),
            ("sh -c 'python3 -I .harness/tools/gates.py test --plan; ./scripts/harness gate test'", True),
            ("python3 -I .harness/tools/gates.py test --pl", False),
            ("python3 -I .harness/tools/gates.py test # --plan", True),
            ("./scripts/harness gate test --args --plan", True),
            ("python3 -I .harness/tools/gates.py test --plan && ./scripts/harness gate test", True),
            ("project-test --plan", True),
        ):
            with self.subTest(command=command):
                self.put(".github/workflows/ci.yml", f"jobs:\n  t:\n    steps:\n      - run: {command}\n")
                blockers, _ = harness.completion_report(self.root)
                self.assertEqual(any(note.startswith("no_ci_test:") for note in blockers), not runs)

    @unittest.skipIf(sys.platform == "win32", "POSIX executable bits")
    def test_resolvable_uses_check_cwd_for_relative_path(self):
        name = "harness-path-probe"
        check = {"cwd": "project", "argv": [name]}
        local = self.put(f"project/bin/{name}", "#!/bin/sh\n")
        local.chmod(0o755)
        host = self.put(f"bin/{name}", "#!/bin/sh\n")
        host.chmod(0o755)
        previous = Path.cwd()
        os.chdir(self.root)
        try:
            with patch.dict(os.environ, PATH="bin"):
                with self.subTest("only the check has the executable"):
                    host.unlink()
                    self.assertTrue(harness.resolvable(self.root, check))
                with self.subTest("only the caller has the executable"):
                    (self.root / "project/bin").rename(self.root / "project/moved")
                    host.write_text("#!/bin/sh\n")
                    host.chmod(0o755)
                    self.assertFalse(harness.resolvable(self.root, check))
            with patch.dict(os.environ, PATH=str(host.parent)):
                self.assertTrue(harness.resolvable(self.root, check))
            with patch.dict(os.environ, PATH=""):
                exe = self.put(f"project/{name}", "#!/bin/sh\n")
                exe.chmod(0o755)
                self.assertTrue(harness.resolvable(self.root, check))
            with patch.dict(os.environ):
                os.environ.pop("PATH", None)
                self.assertEqual(harness.resolvable(self.root, {"argv": ["sh"]}),
                                 shutil.which("sh") is not None)
        finally:
            os.chdir(previous)

    def test_status_passes_when_wired_or_waived(self):
        self.cli("init")
        # A command that passes or fails by a flag file, so the same command can
        # produce both the real pass and the deliberate failure status requires.
        self.wire_test_gate(["sh", "-c", "test -f ran.ok"])
        rule = self.root / ".agents/rules/00-project-overview.md"
        rule.write_text("---\ndescription: Project entry points\n---\n# This project\n\nReal modules here.\n")
        self.put(".github/workflows/test.yml",
                 "jobs:\n  test:\n    steps:\n      - run: python3 -I .harness/tools/gates.py test\n")
        self.cli("sync")
        # A runnable, unrun test gate is still blocked: self-attestation is gone.
        self.assertIn("no_test_run", self.cli("status", code=2))
        # A single real pass is not enough; a gate that only ever exits 0 is vacuous.
        (self.root / "ran.ok").write_text("")
        self.assertEqual(self.run_gate("test"), 0)
        self.assertIn("no_test_run", self.cli("status", code=2))
        # Record a deliberate failure of the same command: now it is proven.
        (self.root / "ran.ok").unlink()
        self.assertNotEqual(self.run_gate("test"), 0)
        self.assertIn("failed_gate: test (unit)", self.cli("status", code=2))
        self.put("ran.ok")
        self.assertEqual(self.run_gate("test"), 0)
        proven = self.cli("status")  # exit 0: ledger has both outcomes and the latest passed
        # A clean pass with no waiver says so plainly, not "with N waived".
        self.assertIn("complete: every mechanical readiness check passes", proven)
        self.assertNotIn("waived", proven)
        # An empty project is still a valid path when each gap has a stated reason.
        other = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(other, ignore_errors=True))
        subprocess.run([sys.executable, str(Path(__file__).with_name("harness.py")),
                        "init", "--root", str(other)], check=True, capture_output=True)
        profile = other / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        data["completion"] = {"no_tests": "scaffold only; no runnable tests yet",
                              "generic_overview": "empty project; nothing to describe"}
        profile.write_text(json.dumps(data))
        subprocess.run([sys.executable, str(Path(__file__).with_name("harness.py")),
                        "sync", "--root", str(other)], check=True, capture_output=True)
        done = subprocess.run([sys.executable, str(Path(__file__).with_name("harness.py")),
                               "status", "--root", str(other)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("waived", done.stdout)
        # Exit 0 but the summary must disclose the waiver count, not read as a clean pass.
        self.assertIn("complete with 2 waived check(s)", done.stdout)

    def test_declared_check_outside_every_gate_blocks(self):
        # A project with real checks in no gate must not read as complete; the
        # classic trap is 20 project tests ungated while only a harness self-test
        # is gated. Each ungated check blocks until gated or given a reason.
        self.cli("init")
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        data["checks"] = {"unit": {"cwd": ".", "argv": ["true"], "timeout": 60},
                          "host-games": {"cwd": ".", "argv": ["true"], "timeout": 60}}
        data["gates"] = {"test": ["unit"]}
        profile.write_text(json.dumps(data))
        self.cli("sync")
        report = self.cli("status", code=2)
        self.assertIn("ungated_check: host-games", report)
        self.assertNotIn("ungated_check: unit", report)  # unit is gated
        # A per-check reason in profile.ungated turns the block into a visible waiver.
        data = json.loads(profile.read_bytes())
        data["ungated"] = {"host-games": "slow integration suite; run nightly, not in the PR gate"}
        profile.write_text(json.dumps(data))
        self.cli("sync")
        report = self.cli("status", code=2)  # still blocked on no_test_run, but not ungated
        self.assertNotIn("ungated_check", report)
        self.assertIn("ungated:host-games", report)

    def test_ci_runs_test_detects_real_jobs_not_comments(self):
        targets = [["gates.py", "test"], ["go", "test", "./..."]]
        # A commented-out command must not count as a CI test job.
        self.put(".github/workflows/ci.yml",
                 "jobs:\n  t:\n    steps:\n      # - run: go test ./...\n      - run: echo build\n")
        self.assertFalse(harness.ci_runs_test(self.root, targets))
        # The project's own test command run directly (not via gates.py) counts.
        self.put(".github/workflows/ci.yml",
                 "jobs:\n  t:\n    steps:\n      - run: go test ./...\n")
        self.assertTrue(harness.ci_runs_test(self.root, targets))
        # So does invoking the gate wrapper.
        self.put(".github/workflows/ci.yml",
                 "jobs:\n  t:\n    steps:\n      - run: python3 -I .harness/tools/gates.py test\n")
        self.assertTrue(harness.ci_runs_test(self.root, targets))

    def test_status_matches_ci_test_with_quoted_args(self):
        # The test command's argv carries a quoted argument. Joining argv with
        # spaces and substring-searching the CI file missed the real job because
        # the CI keeps the quotes; token matching sees it.
        self.cli("init")
        self.wire_test_gate(["pytest", "-k", "not slow"])
        self.put(".github/workflows/test.yml",
                 'jobs:\n  t:\n    steps:\n      - run: pytest -k "not slow"\n')
        self.cli("sync")
        report = self.cli("status", code=2)   # other gaps remain; the CI job is detected
        self.assertNotIn("no_ci_test", report)

    def _wire_runner_gate(self, argv, stage="test"):
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        # A gate name defined only under verification.runners, never in checks.
        data.setdefault("verification", {})["runners"] = {
            "suite": {"cwd": ".", "argv": argv, "timeout": 60}}
        data["gates"] = {stage: ["suite"]}
        profile.write_text(json.dumps(data))

    def test_runner_gate_is_recorded_and_proven(self):
        # A test gate pointing at a verification.runners entry must be recorded by
        # gates.py and read by status just like a checks entry, or it can never
        # complete.
        self.cli("init")
        self._wire_runner_gate(["sh", "-c", "test -f ran.ok"])
        rule = self.root / ".agents/rules/00-project-overview.md"
        rule.write_text("---\ndescription: Project entry points\n---\n# This project\n\nReal modules here.\n")
        self.put(".github/workflows/test.yml",
                 "jobs:\n  t:\n    steps:\n      - run: sh -c 'test -f ran.ok'\n")
        self.cli("sync")
        (self.root / "ran.ok").write_text("")
        self.assertEqual(self.run_gate("test"), 0)        # recorded pass
        (self.root / "ran.ok").unlink()
        self.assertNotEqual(self.run_gate("test"), 0)     # recorded deliberate failure
        self.put("ran.ok")
        self.assertEqual(self.run_gate("test"), 0)
        report = self.cli("status")                       # exit 0: runner recognised and proven
        self.assertIn("complete", report)

    @unittest.skipIf(sys.platform == "win32", "POSIX executable bits")
    def test_runner_gate_without_exec_is_reported(self):
        # A runner whose program is not executable must block, not be silently
        # skipped because the name is absent from checks.
        self.cli("init")
        (self.root / "bin").mkdir()
        (self.root / "bin/run.sh").write_text("#!/bin/sh\n")   # left non-executable
        self._wire_runner_gate(["bin/run.sh"])
        self.cli("sync")
        report = self.cli("status", code=2)
        self.assertIn("untested", report)
        self.assertIn("suite", report)

    def test_record_run_binds_outcome_to_the_command(self):
        # A synthetic delivery step (harness-sync) shares no definition with a
        # project check of the same name; its exit must not be recorded for that
        # check, or a check that never really ran looks like it passed.
        self.cli("init")
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        data["checks"] = {"noop": {"cwd": ".", "argv": ["true"], "timeout": 60},
                          "harness-sync": {"cwd": ".", "argv": ["false"], "timeout": 60}}
        data["gates"] = {"pre-push": ["noop"]}
        profile.write_text(json.dumps(data))
        self.cli("sync")
        # pre-push prepends the synthetic harness-sync step; running it must not
        # write a ledger record for the project's own "harness-sync" check.
        self.run_gate("pre-push")
        ledger_path = self.root / ".harness/gate-runs.json"
        ledger = json.loads(ledger_path.read_bytes()) if ledger_path.is_file() else {}
        self.assertNotIn("harness-sync", ledger)

    def test_broken_covers_undefined_and_argvless_gate_names(self):
        # status must refuse "ready" for exactly what gates.py would refuse to run:
        # a gate name with no definition, or a runner with no argv.
        self.cli("init")
        self.wire_test_gate(["true"])
        self.cli("sync")                       # a valid profile first
        profile = self.root / ".harness/profile.json"
        data = json.loads(profile.read_bytes())
        # Hand-edit past sync validation: a gate points at a vanished check, and a
        # runner-backed gate has no command.
        data["gates"]["build"] = ["removed-build"]
        data.setdefault("verification", {})["runners"] = {"halfwired": {"cwd": ".", "timeout": 60}}
        data["gates"]["lint"] = ["halfwired"]
        profile.write_text(json.dumps(data))
        report = self.cli("status", code=2)
        self.assertIn("untested", report)
        self.assertIn("removed-build", report)
        self.assertIn("halfwired", report)

    def test_status_blocks_every_gate_gates_py_rejects(self):
        # status must never read "ready" for a gate gates.py would refuse to plan.
        # Each mutation breaks the build check (or the gate list) the way gates.py
        # rejects; status must stay blocked, matching gates.py exit != 0.
        py = sys.executable
        self.cli("init")
        profile = self.root / ".harness/profile.json"
        base = json.loads(profile.read_bytes())
        base["discovery"] = "manual"
        base["checks"] = {"unit": {"cwd": ".", "argv": ["sh", "-c", "test -f ran.ok"], "timeout": 60},
                          "b": {"cwd": ".", "argv": [py, "-c", "pass"], "timeout": 60}}
        base["gates"] = {"test": ["unit"], "build": ["b"]}
        base["completion"] = {"generic_overview": "scaffold", "no_ci_test": "scaffold"}
        profile.write_text(json.dumps(base))
        self.cli("sync")
        # Prove the test gate so only the mutated build gate can block the run.
        (self.root / "ran.ok").write_text("")
        self.assertEqual(self.run_gate("test"), 0)
        (self.root / "ran.ok").unlink()
        self.assertNotEqual(self.run_gate("test"), 0)
        (self.root / "ran.ok").write_text("")             # a clean pass stays recorded
        self.assertEqual(self.run_gate("test"), 0)
        self.assertEqual(self.cli("status", code=0) and True, True)  # unmutated: complete

        def gate_rc(stage):
            return subprocess.run([py, str(Path(__file__).with_name("gates.py")), stage],
                                  cwd=self.root, capture_output=True, text=True).returncode

        import copy
        mutations = {
            "timeout zero": lambda p: p["checks"]["b"].update(timeout=0),
            "timeout string": lambda p: p["checks"]["b"].update(timeout="5"),
            "cwd outside project": lambda p: p["checks"]["b"].update(cwd=".."),
            "cwd absolute": lambda p: p["checks"]["b"].update(cwd="/tmp"),
            "argv empty element": lambda p: p["checks"]["b"].update(argv=[py, ""]),
            "argv is a string": lambda p: p["checks"]["b"].update(argv="true"),
            "undeclared area": lambda p: p["checks"]["b"].update(areas=["zzz"]),
            "duplicate in build gate": lambda p: p["gates"].update(build=["b", "b"]),
            "non-list stage": lambda p: p["gates"].update(build="oops"),
        }
        for name, mutate in mutations.items():
            data = copy.deepcopy(base)
            mutate(data)
            profile.write_text(json.dumps(data))
            self.assertNotEqual(gate_rc("build"), 0, f"{name}: gates.py should reject")
            self.cli("status", code=2)                    # status must block in lockstep
        # A mutation on the test gate itself must block too.
        for name, mutate in {"test timeout zero": lambda p: p["checks"]["unit"].update(timeout=0),
                             "test duplicate": lambda p: p["gates"].update(test=["unit", "unit"])}.items():
            data = copy.deepcopy(base)
            mutate(data)
            profile.write_text(json.dumps(data))
            self.assertNotEqual(gate_rc("test"), 0, f"{name}: gates.py should reject")
            self.cli("status", code=2)

    def test_gate_ledger_ignored_on_init_and_sync(self):
        # A project set up with init (or upgraded with sync) runs a gate and gets
        # an untracked .harness/gate-runs.json; without the ignore, push.py clean()
        # refuses the push. The ignore must land for init and sync, not just setup.
        for action in ("init", "sync"):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                subprocess.run([sys.executable, str(Path(__file__).with_name("harness.py")),
                                action, "--root", str(root)], check=True, capture_output=True)
                gi = root / ".gitignore"
                self.assertTrue(gi.exists(), f"{action}: no .gitignore")
                self.assertIn(b".harness/gate-runs.json", gi.read_bytes().splitlines(),
                              f"{action}: ledger not ignored")
                before = gi.read_bytes()
                # A second pass changes nothing; --check never writes.
                subprocess.run([sys.executable, str(Path(__file__).with_name("harness.py")),
                                "sync", "--root", str(root)], capture_output=True)
                self.assertEqual(gi.read_bytes(), before, f"{action}: second sync changed .gitignore")
                subprocess.run([sys.executable, str(Path(__file__).with_name("harness.py")),
                                "sync", "--check", "--root", str(root)], capture_output=True)
                self.assertEqual(gi.read_bytes(), before, f"{action}: --check wrote .gitignore")

    def test_ci_runs_test_ignores_strings_and_names(self):
        T = "go test ./..."
        G = "jobs:\n  t:\n    steps:\n"
        # name, expected, kind (g=github, l=gitlab), file text, target
        cases = [
            # A command the CI really runs counts, however it is quoted or prefixed.
            ("gh whole command quoted", True, "g", G + '      - run: "go test ./..."\n', T),
            ("gh single-quoted", True, "g", G + "      - run: 'go test ./...'\n", T),
            ("gh wrapped in bash -c", True, "g", G + "      - run: bash -c 'go test ./...'\n", T),
            ("gh env prefix", True, "g", G + "      - run: CGO_ENABLED=0 go test ./...\n", T),
            ("gh gate command", True, "g", G + "      - run: python3 -I .harness/tools/gates.py test\n",
             "python3 -I .harness/tools/gates.py test"),
            ("gh target keeps quotes", True, "g", G + '      - run: pytest -k "not slow"\n',
             'pytest -k "not slow"'),
            ("gitlab flow sequence", True, "l", 'test:\n  script: ["go test ./..."]\n', T),
            ("gitlab quoted list item", True, "l", 'test:\n  script:\n    - "go test ./..."\n', T),
            ("gitlab list at key column", True, "l", 'test:\n  script:\n  - go test ./...\n', T),
            # A command only echoed, named or commented does not count.
            ("gh echo unquoted", False, "g", G + "      - run: echo go test ./...\n", T),
            ("gh echo quoted", False, "g", G + '      - run: echo "go test ./..."\n', T),
            ("gh name after block", False, "g",
             G + "      - run: |\n          echo hi\n        name: go test ./...\n", T),
            ("gh printf", False, "g", G + "      - run: printf go test ./...\n", T),
            # A trailing comment on a real run line does not count.
            ("gh trailing comment", False, "g",
             G + "      - run: echo skip # go test ./...\n", T),
            # Real compound commands and block scalars still count.
            ("gh compound with pipe", True, "g",
             G + "      - run: cd pkg && go test ./... | tee out.log\n", T),
            ("gh block scalar", True, "g",
             G + "      - run: |\n          export CGO_ENABLED=0\n          go test ./...\n", T),
            ("gitlab before_script list", True, "l",
             "test:\n  before_script:\n    - go test ./...\n", T),
            # Multi-line forms are joined before matching.
            ("gh folded across lines", True, "g",
             G + "      - run: >-\n          go test\n          ./...\n", T),
            ("gh literal continuation", True, "g",
             G + "      - run: |\n          go test \\\n          ./...\n", T),
            ("gitlab multi-line array", True, "l",
             'test:\n  script: [\n    "go test ./..."\n  ]\n', T),
            ("gitlab array first element", True, "l",
             'test:\n  script: ["go test ./...", "npm run build"]\n', T),
        ]
        for name, want, kind, text, target in cases:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                rel = ".github/workflows/c.yml" if kind == "g" else ".gitlab-ci.yml"
                dest = root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(text)
                self.assertEqual(harness.ci_runs_test(root, [shlex.split(target)]), want, name)

    def test_record_run_survives_concurrent_writers(self):
        gates = Path(__file__).with_name("gates.py")
        (self.root / ".harness").mkdir(parents=True, exist_ok=True)
        count = 20
        prog = ("import sys, importlib.util;"
                "s = importlib.util.spec_from_file_location('g', sys.argv[1]);"
                "m = importlib.util.module_from_spec(s); s.loader.exec_module(m);"
                "m.record_run(sys.argv[2], {'cwd': '.', 'argv': ['true']}, 0)")
        procs = [subprocess.Popen([sys.executable, "-c", prog, str(gates), f"check{i}"],
                                  cwd=self.root) for i in range(count)]
        for p in procs:
            p.wait()
        ledger = json.loads((self.root / ".harness/gate-runs.json").read_bytes())
        missing = [f"check{i}" for i in range(count) if f"check{i}" not in ledger]
        self.assertEqual(missing, [], f"lost {len(missing)} of {count} concurrent records")

    def test_record_run_recovers_from_killed_lock_holder(self):
        gates = Path(__file__).with_name("gates.py")
        (self.root / ".harness").mkdir(parents=True, exist_ok=True)
        ready = self.root / "held.flag"
        hold = ("import sys, time, importlib.util;"
                "from pathlib import Path;"
                "s = importlib.util.spec_from_file_location('g', sys.argv[1]);"
                "m = importlib.util.module_from_spec(s); s.loader.exec_module(m);"
                "lock = m._ledger_lock(Path(m.LEDGER)); lock.__enter__();"
                "Path(sys.argv[2]).write_text('held'); time.sleep(120)")
        holder = subprocess.Popen([sys.executable, "-c", hold, str(gates), str(ready)],
                                  cwd=self.root)
        try:
            deadline = time.time() + 10
            while not ready.exists() and time.time() < deadline:
                time.sleep(0.02)
            self.assertTrue(ready.exists(), "lock holder never started")
            holder.kill()                       # die without releasing the lock
            holder.wait()
            prog = ("import sys, importlib.util;"
                    "s = importlib.util.spec_from_file_location('g', sys.argv[1]);"
                    "m = importlib.util.module_from_spec(s); s.loader.exec_module(m);"
                    "m.record_run('after', {'cwd': '.', 'argv': ['true']}, 0)")
            start = time.time()
            subprocess.run([sys.executable, "-c", prog, str(gates)], cwd=self.root,
                           check=True, timeout=30)
            elapsed = time.time() - start
        finally:
            if holder.poll() is None:
                holder.kill()
                holder.wait()
        self.assertLess(elapsed, 8, "write stalled waiting on a dead holder's lock")
        ledger = json.loads((self.root / ".harness/gate-runs.json").read_bytes())
        self.assertIn("after", ledger)

    @unittest.skipIf(sys.platform == "win32", "POSIX executable bits")
    def test_resolvable_requires_executable_program(self):
        import stat
        note = self.root / "note.txt"
        note.write_text("not a program\n")
        absolute = {"cwd": ".", "argv": [str(note)]}
        self.assertFalse(harness.resolvable(self.root, absolute))  # exists but not executable
        note.chmod(note.stat().st_mode | stat.S_IXUSR)
        self.assertTrue(harness.resolvable(self.root, absolute))
        (self.root / "bin").mkdir()
        script = self.root / "bin/run.sh"
        script.write_text("#!/bin/sh\n")
        relative = {"cwd": ".", "argv": ["bin/run.sh"]}
        self.assertFalse(harness.resolvable(self.root, relative))  # exists but not executable
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        self.assertTrue(harness.resolvable(self.root, relative))

    def test_setup_declares_not_complete(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        output = self.cli("setup")
        self.assertIn("NOT complete", output)
        self.assertIn("not complete: no_tests", output)

    def test_template_gitignore_covers_setup_patterns(self):
        # Copying the shipped template set then running `init` must leave no
        # ignore gap that `setup` would have filled; otherwise the run lock
        # stays untracked and the pre-push clean check blocks the push.
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.cli("setup")
        injected = set((self.root / ".gitignore").read_text().split())
        template = Path(__file__).parents[1] / "assets/proveit/.gitignore"
        shipped = set(template.read_text().split())
        self.assertLessEqual(injected, shipped,
                             f"template .gitignore misses setup patterns: {injected - shipped}")

    @unittest.skipIf(sys.platform == "win32", "POSIX executable bits")
    def test_local_only_mode_uses_pre_push_hook_without_ci(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.cli("setup", "--platform", "local")
        self.assertFalse((self.root / ".github").exists())
        self.assertFalse((self.root / ".gitlab").exists())
        self.assertFalse((self.root / ".gitlab-ci.yml").exists())
        self.assertTrue((self.root / ".githooks/pre-push").is_file())
        self.assertTrue((self.root / ".git/hooks/pre-push").is_file())
        self.assertTrue(os.access(self.root / ".git/hooks/pre-push", os.X_OK))
        index = json.loads(self.profile.read_bytes())
        self.assertEqual(index["platform"], "local")
        self.cli("sync", "--check")

        # Wire a real test check and rewrite overview, without wiring gates.pre-push yet.
        self.put(".agents/rules/00-project-overview.md",
                 "---\ndescription: Overview\n---\n\n# Local project\n")
        flag = self.root / "fail.flag"
        profile_path = self.root / ".harness/profile.json"
        profile = json.loads(profile_path.read_bytes())
        self.assertEqual(profile["ci"]["platform"], "local")
        profile["checks"]["unit"] = {
            "argv": [sys.executable, "-c",
                     f"import pathlib, sys; sys.exit(1 if pathlib.Path({str(flag)!r}).exists() else 0)"],
            "cwd": ".", "timeout": 30,
        }
        profile["gates"]["test"] = ["unit"]
        profile_path.write_text(json.dumps(profile, indent=2) + "\n")
        self.cli("sync")
        # Prove both fail and pass via gates.py.
        flag.write_text("1")
        subprocess.run([sys.executable, "-I", ".harness/tools/gates.py", "test"],
                       cwd=self.root, check=False)
        flag.unlink()
        subprocess.run([sys.executable, "-I", ".harness/tools/gates.py", "test"],
                       cwd=self.root, check=True)

        # Without gates.pre-push covering test checks, status blocks on no_hook_test, not no_ci_test.
        report = self.cli("status", code=2)
        self.assertNotIn("no_ci_test", report)
        self.assertIn("no_hook_test", report)

        # Wiring test checks into gates.pre-push satisfies hook evidence with active push.py hook.
        profile["gates"]["pre-push"] = ["unit"]
        profile_path.write_text(json.dumps(profile, indent=2) + "\n")
        self.cli("sync")
        report = self.cli("status", code=0)
        self.assertNotIn("no_ci_test", report)
        self.assertNotIn("no_hook_test", report)
        self.assertNotIn("waived:", report)

        # Removing execute bit on active pre-push hook blocks status again.
        hook = self.root / ".git/hooks/pre-push"
        hook.chmod(0o644)
        self.assertIn("no_hook_test", self.cli("status", code=2))
        hook.chmod(0o755)
        self.cli("status", code=0)

        # Adding a second test check not in gates.pre-push blocks status.
        profile["checks"]["extra"] = {"argv": [sys.executable, "-c", "pass"], "cwd": ".", "timeout": 30}
        profile["gates"]["test"] = ["unit", "extra"]
        profile["completion"] = {"no_test_run": "fixture"}
        profile_path.write_text(json.dumps(profile, indent=2) + "\n")
        self.cli("sync")
        self.assertIn("no_hook_test", self.cli("status", code=2))

        # Local-only repo can later opt into GitHub CI without losing local work.
        self.cli("setup", "--platform", "github")
        self.assertTrue((self.root / ".github/workflows/harness.yml").is_file())
        self.assertEqual(json.loads(self.profile.read_bytes())["platform"], "github")
        self.assertEqual(json.loads(profile_path.read_bytes())["ci"]["platform"], "github")
        report = self.cli("status", code=2)
        self.assertIn("no_ci_test", report)
        self.assertNotIn("no_hook_test", report)

    @unittest.skipIf(sys.platform == "win32", "POSIX executable bits")
    def test_hook_runs_test_respects_custom_hooks_path_and_ignores_comments(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "config", "core.hooksPath", ".custom-hooks"],
                       cwd=self.root, check=True)
        hook = self.put(".custom-hooks/pre-push", "#!/bin/sh\n# pytest -q\necho pytest -q\n./scripts/harness gate test --plan\n")
        hook.chmod(0o755)
        targets = [["pytest", "-q"]]
        gate_targets = [["gates.py", "test"], ["scripts/harness", "gate", "test"]]
        self.assertFalse(harness.hook_runs_test(self.root, targets, gate_targets))

        hook.write_text("#!/bin/sh\nset -eu\n./scripts/harness gate test\n")
        self.assertTrue(harness.hook_runs_test(self.root, targets, gate_targets))

        hook.write_text("#!/bin/sh\nset -eu\npytest -q\n")
        self.assertTrue(harness.hook_runs_test(self.root, targets, gate_targets))

        hook.write_text("#!/bin/sh\nset -eu\nexec python3 -I .harness/tools/push.py --delivery -- \"$1\"\n")
        self.assertFalse(harness.hook_runs_test(self.root, targets, gate_targets, push_covers=False))
        self.assertTrue(harness.hook_runs_test(self.root, targets, gate_targets, push_covers=True))

    @unittest.skipIf(sys.platform == "win32", "POSIX executable bits")
    def test_setup_upgrades_stock_hooks_by_hash_and_preserves_custom_hook(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.cli("setup", "--platform", "local")
        target = self.root / ".git/hooks/pre-push"
        current = (self.root / ".githooks/pre-push").read_bytes()

        # Historical stock hooks (e.g. v1 sync-only and v3 push.py "$1") auto-upgrade.
        for old_stock in (
            b'#!/bin/sh\nset -eu\ncd "$(git rev-parse --show-toplevel)"\n'
            b'exec python3 -I .harness/tools/harness.py sync --check --root .\n',
            b'#!/bin/sh\nset -eu\ncd "$(git rev-parse --show-toplevel)"\n'
            b'exec python3 -I .harness/tools/push.py "$1"\n',
        ):
            target.write_bytes(old_stock)
            target.chmod(0o755)
            output = self.cli("setup")
            self.assertNotIn("review active pre-push hook", output)
            self.assertEqual(target.read_bytes(), current)

        # Previous managed hook hash (future stock hook upgrade) also auto-upgrades.
        simulated_prev = b"#!/bin/sh\nset -eu\n# simulated previous stock hook\n"
        target.write_bytes(simulated_prev)
        target.chmod(0o755)
        harness.setup_summary(self.root, previous_hook=harness.digest(simulated_prev))
        self.assertEqual(target.read_bytes(), current)

        # Custom user hook is never overwritten.
        custom = b"#!/bin/sh\nset -eu\necho custom hook\n"
        target.write_bytes(custom)
        target.chmod(0o755)
        output = self.cli("setup")
        self.assertIn("review active pre-push hook", output)
        self.assertEqual(target.read_bytes(), custom)

    def test_migrate_github_to_local_in_place_keeps_workflows_by_default(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.cli("setup", "--platform", "github")
        wf = self.root / ".github/workflows/harness.yml"
        self.assertTrue(wf.is_file())
        self.assertIn(".github/workflows/harness.yml", json.loads(self.profile.read_bytes())["managed"])
        # Switching between CI providers directly still requires --platform both.
        self.assertIn("--platform both", self.cli("setup", "--platform", "gitlab", code=2))

        # Switching to --platform local detaches CI files while keeping them on disk.
        self.cli("setup", "--platform", "local")
        index = json.loads(self.profile.read_bytes())
        profile = json.loads((self.root / ".harness/profile.json").read_bytes())
        self.assertEqual(index["platform"], "local")
        self.assertEqual(profile["ci"]["platform"], "local")
        self.assertTrue(wf.is_file())
        self.assertNotIn(".github/workflows/harness.yml", index["managed"])
        self.cli("sync", "--check")

        # Removing the detached workflow afterwards does not break sync.
        wf.unlink()
        self.cli("sync", "--check")

    def test_migrate_github_to_local_with_prune_ci_removes_only_unmodified(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.cli("setup", "--platform", "github")
        self.assertIn("--prune-ci requires --platform local", self.cli("setup", "--prune-ci", code=2))

        wf = self.root / ".github/workflows/harness.yml"
        original = wf.read_bytes()
        wf.write_bytes(original + b"\n# custom edit\n")
        self.assertIn("preserve manual changes to .github/workflows/harness.yml",
                      self.cli("setup", "--platform", "local", "--prune-ci", code=2))
        self.assertTrue(wf.is_file())

        # Restoring stock content allows --prune-ci to remove unmodified managed CI files.
        wf.write_bytes(original)
        self.cli("setup", "--platform", "local", "--prune-ci")
        self.assertFalse(wf.exists())
        self.assertFalse((self.root / ".github/workflows/description.yml").exists())
        self.assertFalse((self.root / ".github/PULL_REQUEST_TEMPLATE.md").exists())
        self.assertEqual(json.loads(self.profile.read_bytes())["platform"], "local")
        self.cli("sync", "--check")


if __name__ == "__main__":
    unittest.main()
