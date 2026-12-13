from test_ledger import Ledger
import unittest


class Dashboard(unittest.TestCase):
    setUp = Ledger.setUp
    cli = Ledger.cli
    happy = Ledger.happy

    def test_snapshot_and_escape(self):
        self.happy()
        self.cli("report")
        report = self.root / ".oneforge/report.html"
        self.assertIn("1/1", report.read_text(encoding="utf8"))
        self.source.write_text("print(2)")
        self.cli("add","--check","x=<script>unsafe</script>")
        self.cli("report",code=1)
        page = report.read_text(encoding="utf8")
        self.assertNotIn("<script>",page)
        self.assertIn("&lt;script&gt;",page)
        self.assertIn("STALE",page)
        self.assertIn("0/2",page)

del Ledger
