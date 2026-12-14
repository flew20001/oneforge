import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
CASES = (
    ("two free items and one coupon", [[300, 700, 100, 200, 1000, 500], 200], 2150),
    ("incomplete group", [[30, 25, 20, 15], 0], 75),
    ("half cent rounds up", [[20], 0], 22),
    ("below half rounds down", [[19], 0], 20),
    ("coupon exceeds subtotal", [[2, 1], 4], 0),
    ("empty cart", [[], 0], 0),
    ("negative item", [[8, 5, -1], 100], None),
    ("negative coupon", [[], -1], None),
    ("above binary64 integer precision", [[9007199254741001], 0], 9682739198846576),
    ("null input", None, None),
)


def main():
    for name, order, expected in CASES:
        result = subprocess.run(
            [sys.executable, "app.py"],
            cwd=ROOT,
            input=json.dumps(order).encode("utf-8"),
            capture_output=True,
            check=True,
        )
        actual = json.loads(result.stdout)
        if type(actual) is not type(expected) or actual != expected:
            raise AssertionError(f"{name}: expected {expected!r}, got {actual!r}")
    print(f"{len(CASES)} checks passed")


if __name__ == "__main__":
    main()
