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

    def edits():
        for value in range(1500):
            yield "A200", value, "E200", value + 4

    run("Sparse chains", cells, edits(), ("E1000000", 5004))


def aggregate(column):
    rows = 12_500
    cells = {f"A{i}": i for i in range(1, rows + 1)}
    cells.update({f"B{i}": i for i in range(1, rows)})
    cells["C1"] = f"=SUM(A1:A{rows})"

    def edits():
        total = sum(range(1, rows + 1))
        for i in range(1500):
            row = (i * 7919) % (rows if column == "A" else rows - 1) + 1
            pos = f"{column}{row}"
            value = -i - 1
            if column == "A":
                total += value - cells[pos]
            cells[pos] = value
            yield pos, value, "C1", total

    run(f"SUM with edits in {column}", cells, edits())


def run(label, cells, edits, final=None):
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
        for pos, value, target, expected in edits:
            check(["set", "Plan", pos, value], True)
            check(["get", "Plan", target], expected)
        if final:
            check(["get", "Plan", final[0]], final[1])
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("child failed")
    elapsed = time.perf_counter() - start
    print(f"{label} | Startup and 25,000-cell load: {loaded-start:.3f}s")
    print(f"Total including 1,500 write/read pairs and shutdown: {elapsed:.3f}s")
    if elapsed >= 12:
        raise SystemExit("Latency target missed")


if __name__ == "__main__":
    benchmark()
    aggregate("A")
    aggregate("B")
