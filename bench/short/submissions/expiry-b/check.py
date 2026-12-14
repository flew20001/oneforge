import json
from pathlib import Path
import subprocess
import sys


def main():
    project_root = Path(__file__).resolve().parent
    large = 2**53 + 1
    key = "\u732b"
    cases = [
        ("fixed expiry", [5, [[0, key], [0, "b"], [4, key],
                             [5, key], [5, key], [5, "b"], [10, key]]],
         [False, False, True, False, True, False, False]),
        ("zero TTL", [0, [[0, ""], [0, ""], [1, ""]]], [False, False, False]),
        ("large integers", [large, [[large, "a"], [2 * large - 1, "a"],
                                    [2 * large, "a"]]], [False, True, False]),
        ("empty requests", [10, []], []),
        ("decreasing times", [1, [[3, "a"], [2, "b"]]], None),
        ("negative time", [1, [[-1, "a"]]], None),
        ("negative TTL", [-1, []], None),
        ("null", None, None),
    ]
    for name, request, expected in cases:
        result = subprocess.run(
            [sys.executable, "app.py"],
            cwd=project_root,
            input=json.dumps(request, ensure_ascii=False),
            capture_output=True,
            encoding="utf-8",
            timeout=5,
        )
        if result.returncode or result.stderr:
            raise SystemExit(f"{name}: exit {result.returncode}, stderr={result.stderr!r}")
        try:
            actual = json.loads(result.stdout)
        except ValueError as error:
            raise SystemExit(f"{name}: invalid JSON output {result.stdout!r}") from error
        if json.dumps(actual) != json.dumps(expected):
            raise SystemExit(f"{name}: expected {expected!r}, got {actual!r}")
    print(f"{len(cases)} checks passed")


if __name__ == "__main__":
    main()
