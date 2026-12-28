import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile
import time
import unittest

skills = Path(__file__).resolve().parents[1]/".agents/skills"


@unittest.skipUnless(os.name == "posix", "POSIX process groups")
class Runner(unittest.TestCase):
    def test_cache(self):
        checker = runpy.run_path(str(skills/"goalrun/scripts/contract_coverage.py"))["run_checker"]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"stock.py"
            p.write_text("limit=2")
            stamp = p.stat().st_mtime_ns
            cmd = [sys.executable, "-c", "import stock; print(stock.limit)"]
            subprocess.check_call(cmd, cwd=tmp)
            p.write_text("limit=9")
            os.utime(p, ns=(stamp, stamp))
            self.assertEqual(checker(cmd, tmp, []), 9)

    def test_nested_case_timeout(self):
        tools = skills / "goalrun-harness/scripts"
        gate = runpy.run_path(str(tools / "gates.py"))["run_check"]
        task = 'import time; open("ready","w").close(); time.sleep(1.5); open("leak","w").close()'
        wrapper = (f'import runpy,sys;runpy.run_path({str(tools / "check.py")!r})'
                   f'["run_case"]([sys.executable,"-c",{task!r}], 10)')
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(subprocess.TimeoutExpired):
                gate([sys.executable, "-c", wrapper], tmp, 1, stderr=subprocess.DEVNULL)
            self.assertTrue((Path(tmp) / "ready").exists())
            time.sleep(1.6)
            self.assertFalse((Path(tmp) / "leak").exists())

    def test_interrupt(self):
        runner = skills/"goalrun-harness/scripts/check.py"
        with tempfile.TemporaryDirectory() as tmp:
            task = 'import time; open("ready","w").close(); time.sleep(1); open("leak","w").close()'
            wrapper = f'import runpy,sys;runpy.run_path({str(runner)!r})["run_case"]([sys.executable,"-c",{task!r}], 5)'
            with subprocess.Popen([sys.executable, "-c", wrapper], cwd=tmp, stderr=subprocess.DEVNULL) as proc:
                deadline = time.monotonic()+4
                while not (Path(tmp)/"ready").exists():
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.02)
                proc.send_signal(signal.SIGINT)
                self.assertNotEqual(proc.wait(timeout=4), 0)
                time.sleep(1.1)
                self.assertFalse((Path(tmp)/"leak").exists())


if __name__ == "__main__":
    unittest.main()
