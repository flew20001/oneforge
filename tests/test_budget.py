import subprocess
from pathlib import Path
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/oneforge/skills/oneforge/scripts"))
from oneforge_budget import measure


class Budget(unittest.TestCase):
    def test_output_and_time(self):
        data=b"abc" * 50000
        app=[sys.executable, "-c", "import sys;sys.stdout.buffer.write(sys.stdin.buffer.read()[::-1])"]
        proc,seconds=measure(app,data,seconds=6)
        proc.check_returncode()
        self.assertEqual(proc.stdout,data[::-1])
        self.assertGreater(seconds,0)

    def test_blocked_input_is_timed(self):
        start=time.monotonic()
        with self.assertRaises(TimeoutError):
            measure([sys.executable,"-c","import time;time.sleep(12)"],b"x"*1000000,seconds=.5)
        self.assertLess(time.monotonic()-start,5)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            measure("python",b"",seconds=2)
        with self.assertRaises(ValueError):
            measure([sys.executable],b"",seconds=0)

    def test_failure_status(self):
        proc,_=measure([sys.executable,"-c","raise SystemExit(8)"],b"",seconds=6)
        with self.assertRaises(subprocess.CalledProcessError):
            proc.check_returncode()
