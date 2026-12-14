import json
from pathlib import Path
import subprocess
import sys


def main():
    large_time = 2**53
    cases = [
        ([5, [[0, "a"], [1, "a"], [4, "a"], [5, "a"], [5, "a"]]],
         [False, True, True, False, True]),
        ([2, [[0, "\u96ea"], [0, ""], [1, "\u96ea"], [2, ""], [2, "\u96ea"]]],
         [False, False, True, False, False]),
        ([0, [[0, "a"], [0, "a"], [1, "a"]]], [False, False, False]),
        ([2, [[large_time, "a"], [large_time + 1, "a"], [large_time + 2, "a"]]],
         [False, True, False]),
        ([large_time + 1, [[0, "a"], [large_time, "a"], [large_time + 1, "a"]]],
         [False, True, False]),
        ([2, []], []),
        ([-1, []], None),
        ([1, [[-1, "a"]]], None),
        ([1, [[1, "a"], [0, "b"]]], None),
        (None, None),
    ]

    for number, (request, expected) in enumerate(cases, start=1):
        result = subprocess.run(
            [sys.executable, "app.py"],
            cwd=Path(__file__).resolve().parent,
            input=json.dumps(request, ensure_ascii=False).encode("utf-8"),
            capture_output=True,
            timeout=5,
        )
        if result.returncode or result.stderr:
            raise AssertionError(
                f"Case {number} exited with {result.returncode}: {result.stderr!r}"
            )
        actual = json.loads(result.stdout)
        if json.dumps(actual) != json.dumps(expected):
            raise AssertionError(f"Case {number}: expected {expected!r}, got {actual!r}")

    print(f"{len(cases)} cases passed")


if __name__ == "__main__":
    main()
