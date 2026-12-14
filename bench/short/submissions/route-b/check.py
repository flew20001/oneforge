import json
from pathlib import Path
import subprocess
import sys


CASES = [
    ("empty route", [8, []], 8),
    ("before first departure", [0, [[5, 3, 2]]], 7),
    ("exact connections", [5, [[5, 3, 3], [2, 3, 4]]], 12),
    ("missed departure", [6, [[2, 3, 0], [1, 5, 2]]], 13),
    ("large integers", [9007199254740993, [[0, 2, 1]]], 9007199254740995),
    ("negative start", [-1, []], None),
    ("negative first departure", [0, [[-1, 2, 0]]], None),
    ("zero period", [0, [[0, 2, 1], [0, 0, 1]]], None),
    ("negative period", [0, [[0, -2, 0]]], None),
    ("negative duration", [0, [[0, 2, -1]]], None),
    ("null leg", [0, [None]], None),
    ("null input", None, None),
]


def main():
    root = Path(__file__).resolve().parent
    for name, route, expected in CASES:
        result = subprocess.run(
            [sys.executable, "app.py"],
            input=json.dumps(route),
            encoding="utf-8",
            capture_output=True,
            cwd=root,
            timeout=5,
        )
        try:
            actual = json.loads(result.stdout)
        except ValueError:
            actual = result.stdout
        if result.returncode or result.stderr or type(actual) is not type(expected) or actual != expected:
            sys.exit(
                f"{name}: expected {expected!r}, got {result.stdout!r} "
                f"(exit {result.returncode}, stderr {result.stderr!r})"
            )
    print(f"{len(CASES)} cases passed.")


if __name__ == "__main__":
    main()
