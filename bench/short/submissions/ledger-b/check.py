"""Check the public CLI with independent inputs and expected outputs."""

import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
CASES = (
    ("empty ledger", [0, []], 0),
    ("negative opening", [-1, [["credit", 1]]], None),
    ("ordered changes", [2, [["credit", 3], ["debit", -5]]], 0),
    ("temporary overdraft", [2, [["debit", -3], ["credit", 5]]], None),
    ("exact retry", [5, [["a", -5], ["b", 1], ["a", -5]]], 1),
    ("conflicting retry", [5, [["a", 0], ["a", 1]]], None),
    ("UTF-8 ids", [0, [["\u00e9", 2], ["\u00e9", 2], ["e\u0301", 3]]], 5),
    ("large integers", [2**80, [["debit", -(2**80) + 1]]], 1),
    ("large output", [2**80, [["credit", 1]]], 2**80 + 1),
)


def main():
    for name, data, expected in CASES:
        result = subprocess.run(
            [sys.executable, "app.py"],
            cwd=ROOT,
            input=json.dumps(data, ensure_ascii=False).encode("utf-8"),
            capture_output=True,
        )
        try:
            actual = json.loads(result.stdout)
        except ValueError:
            actual = result.stdout
        if result.returncode or type(actual) is not type(expected) or actual != expected:
            print(
                f"{name}: expected {expected!r}, got {actual!r} "
                f"(exit {result.returncode}, stderr {result.stderr!r})",
                file=sys.stderr,
            )
            return 1

    print(f"{len(CASES)} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
