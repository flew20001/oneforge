import json
from pathlib import Path
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parent
    large = 2**53 + 1
    cases = [
        ([], []),
        (None, None),
        ([[1, 1], [-5, -5]], []),
        ([[2, 4], [0, 2], [2, 2]], [[0, 2], [2, 4]]),
        ([[3, 7], [-4, 0], [0, 5], [1, 2]], [[-4, 0], [0, 7]]),
        ([[3, 4], [0, 2], [1, 5], [0, 2]], [[0, 5]]),
        ([[0, 5], [3, 2]], None),
        ([[large + 1, large + 2], [large, large + 1]],
         [[large, large + 1], [large + 1, large + 2]]),
    ]
    for number, (value, expected) in enumerate(cases, start=1):
        result = subprocess.run(
            [sys.executable, "app.py"],
            cwd=root,
            input=json.dumps(value).encode("utf-8"),
            capture_output=True,
        )
        if result.returncode != 0:
            raise AssertionError(f"Case {number} exited {result.returncode}: {result.stderr!r}")
        actual = json.loads(result.stdout)
        if json.dumps(actual) != json.dumps(expected):
            raise AssertionError(f"Case {number}: expected {expected!r}, got {actual!r}")

    print(f"{len(cases)} cases passed")


if __name__ == "__main__":
    main()
