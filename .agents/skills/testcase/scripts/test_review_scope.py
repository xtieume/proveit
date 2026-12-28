import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ReviewScope(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.put("source", "limit 3")
        self.put("requirements", "R1\nR2\nR3\n")
        self.put("scope", "O1\tR1\tlimit\nO2\tR2\tretry\nO3\tR3\tdeny\n")
        self.put("witnesses", "O1\tTC-A-001\nO2\tTC-A-002\nO3\tTC-A-003\n")
        self.table = ("| ID | Req | Priority | Steps | Expected Result |\n|---|---|---|---|---|\n"
                      "| TC-A-001 | R1 | P1 | try 3 | ok |\n"
                      "| TC-A-002 | R1,R2 | P1 | retry | ok |\n"
                      "| TC-A-003 | R3 | P1 | try 4 | denied |\n")
        self.put("cases", self.table)

    def put(self, name, text):
        (self.root/name).write_text(text, encoding="utf8")

    def check(self, name, previous=None, code=0):
        command = [sys.executable, "-I", str(Path(__file__).resolve().with_name("review_scope.py"))]
        for key in ("source", "requirements", "scope", "cases", "witnesses"):
            command.extend(["--"+key, key])
        if previous:
            command.extend(["--previous", previous])
        result = subprocess.run(command + ["--out", name], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads((self.root/name).read_text()) if code == 0 else result.stderr

    def test_invalidation(self):
        self.assertEqual(self.check("a")["mode"], "full")
        self.assertIn("repeated", self.check("same", "a", 1))
        self.put("cases", self.table.replace("try 3", "try 2"))
        self.assertEqual(self.check("b", "a")["review"], ["TC-A-001", "TC-A-002"])
        self.put("cases", self.table)
        self.assertIn("repeated", self.check("back", "b", 1))
        self.put("source", "changed")
        self.assertEqual(self.check("c", "b")["mode"], "full")

    def test_stale_snapshot(self):
        self.check("a")
        command = [sys.executable, "-I", str(Path(__file__).resolve().with_name("review_scope.py"))]
        for key in ("source", "requirements", "scope", "cases", "witnesses"):
            command.extend(["--"+key, key])
        command.extend(["--check", "a"])
        self.assertEqual(subprocess.run(command, cwd=self.root, capture_output=True).returncode, 0)
        self.put("cases", self.table.replace("try 3", "try 2"))
        self.assertEqual(subprocess.run(command, cwd=self.root, capture_output=True).returncode, 1)

    def test_rejects_gaps(self):
        self.put("witnesses", "O1\tTC-A-003\n")
        self.assertIn("wrong", self.check("wrong", code=1))
        self.put("witnesses", "O1\tTC-A-001\n")
        self.assertIn("O2", self.check("gap", code=1))
        self.put("scope", "O1\tR1\tlimit\n")
        self.assertIn("R2", self.check("missing", code=1))


if __name__ == "__main__":
    unittest.main()
