import shutil
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / ".agents/skills/goalrun-harness/scripts/check.py"


class Runner(unittest.TestCase):
    def test_timeout_tree(self):
        import time
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "late"
            child = "import time,pathlib;time.sleep(1.5);pathlib.Path('late').touch()"
            parent = "import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',sys.argv[1]]);time.sleep(8)"
            p = subprocess.run([sys.executable, TOOL, "--timeout", "1", "--format", "go",
                                "--case", "x", "--", sys.executable, "-c", parent, child],
                               cwd=tmp, capture_output=True, timeout=6)
            self.assertEqual(p.returncode, 2)
            self.assertIn(b"timeout", p.stderr)
            time.sleep(1)
            self.assertFalse(marker.exists())

    def test_junit(self):
        for body, code in (("", 2), ("<testcase name='other'/>", 2),
                           ("<testcase name='x'><skipped/></testcase>", 2),
                           ("<testcase name='x'><error/></testcase>", 2),
                           ("<testcase name='x'/>"*2, 2),
                           ("<testcase name='x'><failure/></testcase>", 1),
                           ("<testcase name='x'/>", 0)):
            xml = "<testsuite>"+body+"</testsuite>"
            p = subprocess.run([sys.executable, TOOL, "--case", "x", "--", sys.executable,
                                "-c", "import sys;open(sys.argv[1],'w').write(sys.argv[2])",
                                "{report}", xml], capture_output=True)
            self.assertEqual(p.returncode, code, p)

    @unittest.skipUnless(shutil.which("go"), "Go unavailable")
    def test_real_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "go.mod").write_text("module example.org/demo\n\ngo 1.20\n")
            src = root / "room_test.go"
            def run(name, amount, expected):
                src.write_text('package room\nimport "testing"\nfunc TestRoom(t *testing.T){'
                               'if '+str(amount)+'!=100 { t.Fatal("overcharge") }}\n')
                p = subprocess.run([sys.executable, TOOL, "--format", "go", "--case", name,
                                    "--", "go", "test", "-json", "-count=1", "./..."],
                                   cwd=root, capture_output=True)
                self.assertEqual(p.returncode, expected, p)
            run("TestRoom",100,0)
            run("TestOther",100,2)
            run("TestRoom",200,1)
            run("TestRoom",100,0)


if __name__ == "__main__":
    unittest.main()
