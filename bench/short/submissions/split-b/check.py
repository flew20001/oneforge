import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parent


class BillSplitTests(unittest.TestCase):
    def test_cli(self):
        large = 2**53
        cases = [
            ("largest remainder", [11, [1, 2, 3]], [2, 4, 5]),
            ("stable ties", [2, [1, 1, 1]], [1, 1, 0]),
            ("zero weight", [7, [0, 5]], [0, 7]),
            ("zero cents", [0, [3, 2]], [0, 0]),
            ("large weights", [1, [large, large + 1]], [0, 1]),
            ("large cents", [large + 1, [1, 1]], [large // 2 + 1, large // 2]),
            ("negative cents", [-1, [1]], None),
            ("negative weight", [1, [-1, 2]], None),
            ("empty weights", [1, []], None),
            ("zero total weight", [1, [0, 0]], None),
            ("null input", None, None),
        ]
        for name, value, expected in cases:
            with self.subTest(name=name):
                result = subprocess.run(
                    [sys.executable, "app.py"],
                    cwd=ROOT,
                    input=json.dumps(value),
                    capture_output=True,
                    encoding="utf-8",
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, "")
                answer = json.loads(result.stdout)
                self.assertEqual(answer, expected)
                if expected is not None:
                    self.assertTrue(all(type(share) is int for share in answer))


if __name__ == "__main__":
    unittest.main()
