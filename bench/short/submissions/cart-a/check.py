import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parent


class CheckoutTests(unittest.TestCase):
    def test_checkout(self):
        cases = [
            ("empty cart", [[], 0], 0),
            ("two items both payable", [[100, 200], 0], 323),
            ("sort and discount each group", [[200, 600, 400, 100, 500, 300], 50], 1666),
            ("charge remaining items", [[100, 100, 100, 100], 0], 323),
            ("floor after coupon", [[100, 200, 300], 550], 0),
            ("tax below half cent", [[19], 0], 20),
            ("tax exactly half cent", [[20], 0], 22),
            ("negative price", [[10, -1], 100], None),
            ("negative coupon", [[], -1], None),
            ("large exact total", [[10**20 + 20], 0], 107500000000000000022),
        ]
        for label, value, expected in cases:
            with self.subTest(label=label):
                result = subprocess.run(
                    [sys.executable, "app.py"],
                    cwd=ROOT,
                    input=json.dumps(value),
                    capture_output=True,
                    encoding="utf-8",
                    timeout=5,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                answer = json.loads(result.stdout)
                self.assertIs(type(answer), type(expected))
                self.assertEqual(answer, expected)


if __name__ == "__main__":
    unittest.main()
