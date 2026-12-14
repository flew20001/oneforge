"""Behavioral coverage of sessions and repeatable checks."""
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest

from test_ledger import Ledger, SCRIPT


class Sessions(unittest.TestCase):
    cli = Ledger.cli
    happy = Ledger.happy
    setUp = Ledger.setUp

    def checkpoint(self, summary="built", action="retest"):
        self.cli("checkpoint", "--summary", summary, "--next", action,
                 "--decision", "one < two")

    def resume(self):
        return json.loads(self.cli("resume", "--json"))

    def script(self, name="app", text="print(123)"):
        path = self.root / "checks" / (name + ".py")
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        return path

    def test_resume_from_legacy_project(self):
        self.happy()
        data = self.resume()
        self.assertIsNone(data["changes"])
        self.assertEqual([],data["outstanding"])
        self.checkpoint()
        self.assertEqual([],self.resume()["outstanding"])
        self.assertEqual(self.resume()["checkpoint"]["next"], "retest")

    def test_only_paths_and_summary_saved(self):
        self.source.write_text("sensitive contents")
        self.checkpoint()
        self.assertNotIn("sensitive contents", self.plan.read_text())
        previous = self.plan.read_bytes()
        self.resume()
        self.assertEqual(previous,self.plan.read_bytes())

    def test_change_list_and_recovery(self):
        other = self.root / "other.py"
        other.write_text("old")
        self.happy()
        self.checkpoint()
        other.rename(self.root / "new.py")
        self.source.write_text("pass")
        data = self.resume()
        self.assertEqual(data["changes"],dict(added=["new.py"],removed=["other.py"],modified=["main.py"]))
        self.assertEqual(data["outstanding"],["app"])
        self.checkpoint("updated","finish")
        self.assertEqual(self.resume()["checkpoint"]["decisions"],["one < two"])
        self.assertFalse(any(self.resume()["changes"].values()))

    def test_report_escapes_checkpoint_and_warns(self):
        self.checkpoint("<script>alert(1)</script>", "<b>review</b>")
        self.source.write_text("pass")
        self.cli("report",code=1)
        html=(self.root/".oneforge/report.html").read_text(encoding="utf8")
        self.assertIn("SOURCE CHANGED", html)
        for token in ("<script>", "<b>review</b>", "one < two"):
            self.assertNotIn(token,html)

    def test_verify_full_and_subset(self):
        self.script(text="from pathlib import Path; assert Path('main.py').exists()")
        bad=self.script("extra","raise SystemExit(9)")
        self.cli("add","--check","extra=second")
        self.cli("verify","--reviewed",self.resume()["snapshot"], code=1)
        self.assertEqual(self.resume()["outstanding"],["extra"])
        bad.write_text("print(1)")
        digest=self.resume()["snapshot"]
        self.cli("verify","--reviewed",digest,"extra")
        self.assertEqual(self.resume()["outstanding"],["app"])
        self.cli("verify","--reviewed",digest)
        self.assertEqual(self.resume()["outstanding"],[])

    def test_changed_script_refused(self):
        path = self.script()
        digest=self.resume()["snapshot"]
        path.write_text("open('marker','w').close()")
        self.cli("verify","--reviewed",digest,code=2)
        self.assertFalse((self.root/"marker").exists())

    def test_missing_scripts_refused_before_running_any(self):
        self.script(text="open('marker','w').close()")
        self.cli("add","--check","missing=second")
        self.cli("verify","--reviewed",self.resume()["snapshot"],code=2)
        self.assertFalse((self.root/"marker").exists())

    def test_writing_during_suite_stops_later_checks(self):
        self.script(text="open('marker','w').close()")
        self.script("extra","open('unexpected','w').close()")
        self.cli("add","--check","extra=second")
        self.cli("verify","--reviewed",self.resume()["snapshot"],code=1)
        self.assertTrue((self.root/"marker").exists())
        self.assertFalse((self.root/"unexpected").exists())
        self.assertEqual([x["state"] for x in self.resume()["checks"]],["changed","pending"])

    def test_writer_collision_and_release(self):
        command = [sys.executable, str(SCRIPT), "run", "app", "--",sys.executable, "-c",
                   "import time; from pathlib import Path; "
                   "Path('.oneforge/ready').touch(); time.sleep(1.4)"]
        with subprocess.Popen(command, cwd=self.root, stdout=subprocess.DEVNULL) as proc:
            for _ in range(90):
                if (self.root/".oneforge/ready").exists():
                    break
                time.sleep(.03)
            self.assertEqual(self.resume()["checks"][0]["state"],"running")
            self.cli("add","--check","extra=more",code=2)
            self.assertEqual(proc.wait(timeout=6),0)
        self.cli("add","--check","extra=more")
        self.assertEqual(self.resume()["outstanding"],["extra"])

    def test_reject_malformed_key(self):
        plan=json.loads(self.plan.read_text())
        plan["checks"]["../escape"] = plan["checks"].pop("app")
        self.plan.write_text(json.dumps(plan))
        self.cli("resume",code=2)


del Ledger
