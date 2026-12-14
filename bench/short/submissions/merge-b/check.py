import json
from pathlib import Path
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parent
    large = 2**53
    cases = [
        ("empty", [], []),
        ("zero lengths", [[1, 1], [-2, -2]], []),
        ("touching", [[2, 4], [0, 2]], [[0, 2], [2, 4]]),
        ("overlap and containment", [[1, 6], [-5, 0], [-1, 2], [-4, -3]],
         [[-5, 6]]),
        ("reversed inside valid range", [[0, 8], [5, 2]], None),
        ("null", None, None),
        ("large integers", [[large + 1, large + 2], [large, large + 1]],
         [[large, large + 1], [large + 1, large + 2]]),
        ("duplicate ranges", [[1, 3], [1, 3]], [[1, 3]]),
    ]

    for name, ranges, expected in cases:
        run = subprocess.run(
            [sys.executable, "app.py"],
            input=json.dumps(ranges),
            capture_output=True,
            encoding="utf-8",
            cwd=root,
            timeout=5,
            check=False,
        )
        if run.returncode or run.stderr:
            raise SystemExit(f"{name}: exit {run.returncode}, stderr {run.stderr!r}")
        actual = json.loads(run.stdout)
        if json.dumps(actual) != json.dumps(expected):
            raise SystemExit(f"{name}: expected {expected!r}, got {actual!r}")

    print(f"{len(cases)} checks passed")


if __name__ == "__main__":
    main()
