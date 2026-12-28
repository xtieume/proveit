import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import unittest
from copy import deepcopy

repo = Path(__file__).resolve().parents[1]
root = repo / ".agents/skills/goalrun-harness"
policy = runpy.run_path(str(root / "scripts/policy.py"))


class PinTest(unittest.TestCase):
    def test_goalrun_pin_commit_matches_scripts_sha256(self):
        # check_engine hashes the pinned commit's engine scripts and rejects a
        # mismatch, so the pinned commit and scripts_sha256 must agree or every
        # project that checks out the pin fails `scripts/harness verify`.
        pin = policy["DEFAULTS"]["packages"]["goalrun"]
        commit, path = pin["commit"], pin["path"]
        present = subprocess.run(["git", "-C", str(repo), "cat-file", "-e", commit + "^{commit}"])
        # A shallow checkout may lack the pinned commit; fail loudly, never skip.
        self.assertEqual(present.returncode, 0,
                         f"pinned commit {commit} unavailable; CI must fetch it (fetch-depth: 0)")
        # check_engine hashes the *.py beside the engine (<path>/scripts), not the skill root.
        listing = subprocess.check_output(
            ["git", "-C", str(repo), "ls-tree", "--name-only", commit, path + "/scripts/"], text=True)
        scripts = sorted(n for n in listing.splitlines() if n.endswith(".py"))
        digest = hashlib.sha256()
        for name in scripts:
            blob = subprocess.check_output(["git", "-C", str(repo), "show", f"{commit}:{name}"])
            digest.update(name.rsplit("/", 1)[-1].encode() + b"\0" + blob.replace(b"\r\n", b"\n") + b"\0")
        self.assertEqual(digest.hexdigest(), pin["scripts_sha256"],
                         f"goalrun scripts at {commit} do not hash to the pinned scripts_sha256")

    def test_assets(self):
        assets = root / "assets/proveit/.harness"
        data = json.loads((assets / "profile.json").read_text())
        self.assertEqual(data, policy["DEFAULTS"])
        self.assertEqual(json.loads((assets / "profile.schema.json").read_text()), policy["schema"]())
        self.assertEqual(set(data["packages"]), {"code_review_expert", "goalrun"})

    def test_migration(self):
        data = deepcopy(policy["DEFAULTS"])
        data.update(data.pop("packages"))
        data["code_review_expert"]["commit"] = "1" * 40
        del data["code_review_expert"]["version"]
        data["packages"] = {"other": {"path": "local"}}
        migrated, _ = policy["prepare"](data, "github", [], {})
        pins = migrated["packages"]
        self.assertEqual(pins["code_review_expert"]["version"], "1" * 40)
        self.assertEqual(pins["goalrun"], policy["DEFAULTS"]["packages"]["goalrun"])
        self.assertEqual(pins["other"], {"path": "local"})
        self.assertNotIn("goalrun", migrated)
        self.assertNotIn("code_review_expert", migrated)
        self.assertEqual(policy["prepare"](deepcopy(migrated), "github", [], {})[0], migrated)
        pins["goalrun"]["commit"] = "main"
        with self.assertRaises(ValueError):
            policy["prepare"](migrated, "github", [], {})

    def test_reference_pin(self):
        pin = dict(policy["DEFAULTS"]["packages"]["goalrun"], version="2.1.2",
                   commit="fee3b7cb5291e1c8cbd56ee88417ca0ad012ae4e", note="local")
        del pin["scripts_sha256"]
        result, _ = policy["prepare"]({"schema": 1, "goalrun": pin}, "github", [], {})
        self.assertEqual(result["packages"]["goalrun"]["note"], "local")
        self.assertTrue(result["packages"]["goalrun"]["scripts_sha256"].startswith("7e3335d2"))

    def test_evidence_defaults(self):
        data = deepcopy(policy["DEFAULTS"])
        data.pop("discovery_ignore")
        data["evidence"]["ui"] = {"screens": ["popup.png"], "argv": ["node", "capture.cjs"]}
        migrated, _ = policy["prepare"](data, "github", [], {})
        self.assertEqual(migrated["discovery_ignore"], [])
        self.assertEqual(migrated["evidence"]["ui"], {
            "screens": ["popup.png"], "argv": ["node", "capture.cjs"], "timeout": 120, "baseline_dir": ""})
        for bad in ([" "], [1], "cache"):
            with self.assertRaises(ValueError):
                policy["prepare"](dict(data, discovery_ignore=bad), "github", [], {})

    def test_conflict(self):
        data = deepcopy(policy["DEFAULTS"])
        data["goalrun"] = dict(data["packages"]["goalrun"], commit="1" * 40)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            policy["prepare"](data, "github", [], {})


if __name__ == "__main__":
    unittest.main()
