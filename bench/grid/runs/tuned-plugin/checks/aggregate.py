"""Measure the public JSON protocol with synchronous edits and reads."""
import json
from pathlib import Path
import subprocess
import sys
import time
from threading import Timer


def measure(column, size=12500, pairs=1500):
    numbers = list(range(1, size + 1))
    cells = {f"A{i}": i for i in numbers}
    cells.update({f"B{i}": -i for i in numbers[:-1]})
    cells["C1"] = f"=SUM(A1:A{size})"
    app = Path(__file__).resolve().parents[1] / "app.py"
    start = time.perf_counter()
    with subprocess.Popen([sys.executable, str(app)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, encoding="utf-8") as child:
        timer = Timer(12, child.kill)
        timer.start()
        try:
            def check(request, expected):
                child.stdin.write(json.dumps(request) + "\n")
                child.stdin.flush()
                line = child.stdout.readline()
                if not line:
                    raise RuntimeError(f"{column} child stopped after {time.perf_counter()-start:.3f}s")
                actual = json.loads(line)
                if type(actual) is not type(expected) or actual != expected:
                    raise AssertionError((request[0], expected, actual))

            check(["sheet", "Plan"], True)
            check(["batch", "Plan", cells], True)
            loaded = time.perf_counter() - start
            for i in range(pairs):
                index = (i * 7919) % (size if column == "A" else size - 1)
                value = -2 * size - i
                check(["set", "Plan", f"{column}{index + 1}", value], True)
                if column == "A":
                    numbers[index] = value
                check(["get", "Plan", "C1"], sum(numbers))
            child.stdin.close()
            if child.wait():
                raise RuntimeError("app exited unsuccessfully")
        finally:
            timer.cancel()
    elapsed = time.perf_counter() - start
    print(f"{column}: {pairs} edits and reads in {elapsed:.3f}s including {loaded:.3f}s startup/load")
    if elapsed >= 12:
        raise AssertionError("12 second limit exceeded")


if __name__ == "__main__":
    for target in "BA":
        measure(target)
