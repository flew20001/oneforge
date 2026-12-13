"""Integration tests, always outside the checkout."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/oneforge/skills/oneforge/scripts/forge.py"


class Ledger(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "main.py"
        self.source.write_text("print(1)", encoding="utf8")
        self.plan = self.root / ".oneforge/plan.json"
        self.cli("init", "--check", "app=starts", "--assume", "local")

    def cli(self, *args, code=0):
        p = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.root,
                           capture_output=True, text=True, timeout=12)
        self.assertEqual(p.returncode, code, p.stderr + p.stdout)
        return p.stdout

    def happy(self):
        self.cli("run", "app", "--", sys.executable, "main.py")
        self.assertIn("1/1 current", self.cli("status"))

    def test_roundtrip(self):
        self.assertIn("PENDING", self.cli("status", code=1))
        self.happy()
        self.cli("add","--check","extra=export")
        self.assertIn("1/2 current", self.cli("status", code=1))

    def test_content_drift_and_recovery(self):
        self.happy()
        self.source.write_text("print(2)")
        self.assertIn("STALE", self.cli("status",code=1))
        self.happy()
        self.source.rename(self.root / "other.py")
        self.assertIn("STALE", self.cli("status",code=1))

    def test_reject_overwrite_and_unknown(self):
        saved = self.plan.read_bytes()
        self.cli("init","--check","test=reset",code=2)
        self.cli("add","--check","x=extra","--check","app=duplicate",code=2)
        self.cli("run","bad","--",sys.executable,"main.py",code=2)
        self.assertEqual(saved,self.plan.read_bytes())

    def test_failure_replaces_green(self):
        self.happy()
        self.cli("run","app","--",sys.executable,"-c","raise SystemExit(7)",code=1)
        self.assertEqual(json.loads(self.plan.read_text())["checks"]["app"]["code"],7)
        self.assertIn("FAIL",self.cli("status",code=1))

    def test_changed_during_run(self):
        self.cli("run","app","--",sys.executable,"-c","open('changed','w').close()",code=1)
        self.assertIn("CHANGED",self.cli("status",code=1))

    def test_timeout_and_missing_command(self):
        self.cli("run","--timeout","1","app","--",sys.executable,"-c","import time; time.sleep(5)",code=1)
        self.assertIn("TIMEOUT",self.cli("status",code=1))
        self.cli("run","app","--","oneforge_no_such_executable_999",code=1)
        self.assertIn("ERROR",self.cli("status",code=1))

    def test_no_argv_or_output_saved(self):
        self.cli("run","app","--",sys.executable,"-c","print('sample_value')")
        self.assertNotIn("sample_value",self.plan.read_text())

    def test_no_shell_expansion(self):
        self.cli("run","app","--",sys.executable,"-c",
                 "import sys; assert sys.argv[1] == 'x & y'", "x & y")
        self.assertIn("1/1 current", self.cli("status"))

    def test_bad_plan(self):
        self.plan.write_text("{}")
        self.cli("status",code=2)


if __name__ == "__main__":
    unittest.main()
