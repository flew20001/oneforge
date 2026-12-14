import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BIG = 2**53
CASES = [
    ("empty leaderboard", [], []),
    ("null", None, None),
    ("empty ID rejects all rows", [["ok", 3], ["", 0]], None),
    (
        "maxima, stable ties, and dense ranks",
        [["a", -3], ["b", 4], ["c", 9], ["a", 4], ["c", -8], ["d", -2]],
        [["c", 9, 1], ["a", 4, 2], ["b", 4, 2], ["d", -2, 3]],
    ),
    (
        "negative ties",
        [["a", -5], ["b", -2], ["c", -2], ["a", -3]],
        [["b", -2, 1], ["c", -2, 1], ["a", -3, 2]],
    ),
    (
        "UTF-8 and exact integers",
        [["\u96ea", BIG], [" ", BIG + 1]],
        [[" ", BIG + 1, 1], ["\u96ea", BIG, 2]],
    ),
]


def main():
    for label, rows, expected in CASES:
        completed = subprocess.run(
            [sys.executable, "app.py"],
            cwd=ROOT,
            input=json.dumps(rows, ensure_ascii=False).encode("utf-8"),
            capture_output=True,
            timeout=5,
            check=True,
        )
        actual = json.loads(completed.stdout.decode("utf-8"))
        if completed.stderr or actual != expected:
            raise SystemExit(
                f"{label}: expected {expected!r}, got {actual!r}; "
                f"stderr={completed.stderr!r}"
            )
    print(f"{len(CASES)} black-box checks passed")


if __name__ == "__main__":
    main()
