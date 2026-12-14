import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parent


class LeaderboardTests(unittest.TestCase):
    def check_result(self, entries, expected):
        result = subprocess.run(
            [sys.executable, "app.py"],
            cwd=ROOT,
            input=json.dumps(entries, ensure_ascii=False).encode("utf-8"),
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
        self.assertEqual(json.loads(result.stdout.decode("utf-8")), expected)

    def test_duplicates_and_first_appearance_ties(self):
        self.check_result(
            [["a", 1], ["b", 9], ["c", 4], ["a", 9], ["b", 2], ["d", 4]],
            [["a", 9, 1], ["b", 9, 1], ["c", 4, 2], ["d", 4, 2]],
        )

    def test_large_integers_and_negative_scores(self):
        large = 2**53
        unicode_id = "\u5c0f\u660e"
        self.check_result(
            [[unicode_id, large], ["high", large + 1], ["low", -3], ["lowest", -8]],
            [["high", large + 1, 1], [unicode_id, large, 2], ["low", -3, 3],
             ["lowest", -8, 4]],
        )

    def test_empty_id(self):
        self.check_result([["valid", 10], ["", 0]], None)

    def test_null_input(self):
        self.check_result(None, None)

    def test_empty_leaderboard(self):
        self.check_result([], [])


if __name__ == "__main__":
    unittest.main()
