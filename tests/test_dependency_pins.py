import json
from pathlib import Path
import runpy
import unittest

root = Path(__file__).resolve().parents[1] / ".agents/skills/goalrun-harness"
policy = runpy.run_path(str(root / "scripts/policy.py"))


class PinTest(unittest.TestCase):
    def test_migration(self):
        assets = root / "assets/proveit/.harness"
        data = json.loads((assets / "profile.json").read_text())
        self.assertEqual(data, policy["DEFAULTS"])
        self.assertEqual(json.loads((assets / "profile.schema.json").read_text()), policy["schema"]())
        del data["goalrun"]
        data["code_review_expert"]["commit"] = "1" * 40
        del data["code_review_expert"]["version"]
        migrated, _ = policy["prepare"](data, "github", [], {})
        self.assertEqual(migrated["code_review_expert"]["version"], "1" * 40)
        self.assertEqual(migrated["goalrun"], policy["DEFAULTS"]["goalrun"])
        migrated["goalrun"] = dict(migrated["goalrun"], commit="main")
        with self.assertRaises(ValueError):
            policy["prepare"](migrated, "github", [], {})


if __name__ == "__main__":
    unittest.main()
