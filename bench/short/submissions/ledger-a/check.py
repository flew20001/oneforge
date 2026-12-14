import json
from pathlib import Path
import subprocess
import sys


CASES = [
    ("empty ledger", [0, []], 0),
    ("positive opening", [7, []], 7),
    ("negative opening", [-1, [["credit", 2]]], None),
    ("exact retry", [3, [["debit", -3], ["credit", 1], ["debit", -3]]], 1),
    ("conflicting amount", [0, [["zero", 0], ["zero", 1]]], None),
    ("temporary overdraft", [1, [["debit", -2], ["credit", 2]]], None),
    ("large amount and Unicode ID", [2**80, [["\u00e9", -(2**80 - 1)]]], 1),
    ("large closing balance", [2**80, [["credit", 3]]], 2**80 + 3),
]


def main():
    project_root = Path(__file__).resolve().parent
    failures = 0
    for name, value, expected in CASES:
        result = subprocess.run(
            [sys.executable, "app.py"],
            cwd=project_root,
            input=json.dumps(value, ensure_ascii=False),
            encoding="utf-8",
            capture_output=True,
        )
        try:
            actual = json.loads(result.stdout)
        except ValueError:
            actual = result.stdout
        if (
            result.returncode != 0
            or result.stderr
            or type(actual) is not type(expected)
            or actual != expected
        ):
            failures += 1
            print(
                f"{name}: expected {expected!r}, got {actual!r} "
                f"(exit {result.returncode}, stderr {result.stderr!r})",
                file=sys.stderr,
            )
    if failures:
        return 1
    print(f"{len(CASES)} cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
