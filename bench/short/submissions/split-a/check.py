import json
from pathlib import Path
import subprocess
import sys
import unittest


class BillSplitterTests(unittest.TestCase):
    def test_cli(self):
        large = 2**53
        cases = [
            ([11, [1, 2, 3]], [2, 4, 5]),
            ([2, [1, 1, 1]], [1, 1, 0]),
            ([1, [0, 3, 0]], [0, 1, 0]),
            ([0, [2, 1]], [0, 0]),
            ([large + 1, [1, 1]], [large // 2 + 1, large // 2]),
            ([1, [large, large + 1]], [0, 1]),
            ([-1, [1]], None),
            ([1, [-1, 2]], None),
            ([1, []], None),
            ([1, [0, 0]], None),
        ]
        root = Path(__file__).resolve().parent
        for data, expected in cases:
            with self.subTest(data=data):
                result = subprocess.run(
                    [sys.executable, "app.py"],
                    cwd=root,
                    input=json.dumps(data),
                    capture_output=True,
                    encoding="utf-8",
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), expected)


if __name__ == "__main__":
    unittest.main()
