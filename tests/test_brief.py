import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


CLI = Path(__file__).resolve().parents[1] / "plugins/oneforge/skills/oneforge/scripts/forge.py"


class BriefTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, "-X", "utf8", str(CLI), *args],
                                cwd=self.root, capture_output=True, encoding="utf8")
        self.assertEqual(expected, result.returncode, result.stderr + result.stdout)
        return result.stdout

    def test_preview_has_no_writes(self):
        for text, kind in [("客户关系管理", "crm"), ("inventory system", "stock"),
                           ("预约管理", "booking"), ("Help desk", "support"),
                           ("convert CSV", "general")]:
            value = json.loads(self.cli("brief", text))
            self.assertEqual(value["profile"], kind)
            self.assertFalse(value["external_review"])
        self.assertFalse(list(self.root.iterdir()))

    def test_chinese_boundaries(self):
        self.assertEqual(json.loads(self.cli("brief", "做一个CRM系统"))["profile"], "crm")
        self.assertEqual(json.loads(self.cli("brief", "export crmlogs"))["profile"], "general")

    def test_replacements_and_overrides(self):
        result = json.loads(self.cli("brief", "multi-tenant CRM", "--profile", "booking",
                                     "--tenancy", "single", "--omit", "conflict",
                                     "--check", "conflict=Waitlist"))
        self.assertEqual(result["checks"]["conflict"]["goal"], "Waitlist")
        self.assertNotIn("scope", result["checks"])
        self.assertIn("calendar", result["checks"])

    def test_refuse_existing(self):
        self.cli("brief", "stock", "--apply")
        target = self.root / ".oneforge/plan.json"
        initial = target.read_bytes()
        self.cli("brief", "CRM", "--apply", expected=2)
        self.assertEqual(target.read_bytes(), initial)

    def test_reject_ambiguous_edits(self):
        for flags in [("--omit", "journey", "--omit", "rejection"), ("--check", "journey=a"),
                      ("--check", "../a=test"), ("--omit", "oops")]:
            self.cli("brief", "abc", "--apply", *flags, expected=2)
        self.assertFalse((self.root / ".oneforge/plan.json").exists())

    def test_external_review_separate_from_local_count(self):
        data = json.loads(self.cli("brief", "商用多租户 CRM", "--apply"))
        self.assertIn("scope", data["checks"])
        self.assertIn("restore", data["checks"])
        self.assertNotIn("商用", str(data))
        self.assertIn("Outside local checks", self.cli("status", expected=1))
        self.cli("report", expected=1)
        html = (self.root / ".oneforge/report.html").read_text(encoding="utf8")
        self.assertIn("Before deployment", html)
        self.assertIn(f"0/{len(data['checks'])}", html)
        self.assertIn("pending", self.cli("resume", "--json"))
