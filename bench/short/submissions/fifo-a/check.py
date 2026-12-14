import json
import subprocess
import sys
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    large = 2**53 + 1
    cases = [
        ("empty", [], 0),
        ("purchases", [[2, 5], [4, 9]], 46),
        ("FIFO and partial lots", [[3, 10], [4, 7], [-2, -5], [-3, 99]], 14),
        ("sold out", [[1, 5], [-1, 80]], 0),
        ("free inventory", [[3, 0], [1, 8], [-2, 0]], 8),
        ("oversell before purchase", [[-1, 0], [1, 5]], None),
        ("oversell across lots", [[1, 5], [1, 0], [-3, 0]], None),
        ("zero quantity", [[1, 3], [0, 4]], None),
        ("negative purchase cost", [[1, -1]], None),
        ("large exact integers", [[large, large], [-1, 0]], (large - 1) * large),
    ]
    for name, rows, expected in cases:
        result = subprocess.run(
            [sys.executable, "app.py"],
            input=json.dumps(rows),
            capture_output=True,
            encoding="utf-8",
            cwd=root,
        )
        if result.returncode != 0 or result.stdout.strip() != json.dumps(expected):
            raise SystemExit(
                f"{name}: expected {expected!r}, got stdout={result.stdout!r}, "
                f"stderr={result.stderr!r}, exit={result.returncode}"
            )
    print(f"{len(cases)} checks passed")


if __name__ == "__main__":
    main()
