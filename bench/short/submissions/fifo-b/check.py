import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parent


class InventoryCliTests(unittest.TestCase):
    def test_json_transactions(self):
        cases = [
            ("empty", [], 0),
            ("purchase only", [[4, 12], [3, 0]], 48),
            ("partial oldest purchase", [[3, 2], [4, 9], [-2, -99]], 38),
            ("sale across purchases", [[3, 2], [4, 9], [-5, 0]], 18),
            ("interleaved and depleted", [[2, 5], [-1, 0], [3, 8], [-4, 99]], 0),
            ("zero quantity", [[1, 2], [0, 0]], None),
            ("negative purchase cost", [[1, -2]], None),
            ("oversell before replenishment", [[2, 5], [-3, 0], [9, 10]], None),
            ("exact large integers", [[9007199254740993, 7], [-2, 0]], 63050394783186937),
            ("null input", None, None),
        ]

        for name, rows, expected in cases:
            with self.subTest(name=name):
                result = subprocess.run(
                    [sys.executable, "app.py"],
                    cwd=ROOT,
                    input=json.dumps(rows).encode("utf-8"),
                    capture_output=True,
                    timeout=5,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, b"")
                answer = json.loads(result.stdout.decode("utf-8"))
                self.assertIs(type(answer), type(expected))
                self.assertEqual(answer, expected)


if __name__ == "__main__":
    unittest.main()
