"""End-to-end latency check with a single persistent child and blocking pipes."""
import json
from pathlib import Path
import subprocess
import sys
import time


def benchmark():
    cells = {}
    for i in range(1, 5001):
        row = 200 * i
        cells[f"A{row}"] = i
        for src, dst in zip("ABCD", "BCDE"):
            cells[f"{dst}{row}"] = f"={src}{row}+1"
    start = time.perf_counter()
    with subprocess.Popen(
        [sys.executable, str(Path(__file__).with_name("app.py"))],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
    ) as proc:
        def check(request, expected):
            proc.stdin.write(json.dumps(request) + "\n")
            proc.stdin.flush()
            answer = json.loads(proc.stdout.readline())
            if type(answer) is not type(expected) or answer != expected:
                raise AssertionError((request[0], expected, answer))
        check(["sheet", "Plan"], True)
        check(["batch", "Plan", cells], True)
        loaded = time.perf_counter()
        for value in range(1500):
            check(["set", "Plan", "A200", value], True)
            check(["get", "Plan", "E200"], value + 4)
        check(["get", "Plan", "E1000000"], 5004)
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("child failed")
    elapsed = time.perf_counter() - start
    print(f"Startup and 25,000-cell load: {loaded-start:.3f}s")
    print(f"Total including 1,500 write/read pairs and shutdown: {elapsed:.3f}s")
    if elapsed >= 12:
        raise SystemExit("Latency target missed")


if __name__ == "__main__":
    benchmark()
