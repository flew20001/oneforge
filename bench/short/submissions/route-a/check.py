import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
LARGE = 2**53 + 1
CASES = (
    ([7, []], 7),
    ([0, [[5, 3, 2]]], 7),
    ([8, [[5, 3, 0]]], 8),
    ([9, [[5, 3, 2], [1, 4, 6]]], 19),
    ([LARGE, [[0, 2, LARGE]]], 2 * LARGE + 1),
    ([-1, []], None),
    ([0, [[0, 3, 1], [-1, 2, 0]]], None),
    ([0, [[0, 0, 0]]], None),
    ([0, [[0, -1, 0]]], None),
    ([0, [[0, 1, -1]]], None),
)


def main():
    for payload, expected in CASES:
        result = subprocess.run(
            [sys.executable, "app.py"],
            cwd=ROOT,
            input=json.dumps(payload).encode("utf-8"),
            capture_output=True,
        )
        if result.returncode or result.stdout.strip() != json.dumps(expected).encode("utf-8"):
            print(
                f"Input {payload!r}: expected {expected!r}, "
                f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}",
                file=sys.stderr,
            )
            return 1
    print(f"{len(CASES)} cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
