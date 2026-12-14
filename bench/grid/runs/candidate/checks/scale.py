from time import perf_counter
from client import Client

start = perf_counter()
with Client() as check:
    check(True, "sheet", "Plan")
    batch = {}
    for i in range(1, 5001):
        row = i * 193
        batch[f"A{row}"] = i
        for before, after in zip("ACEG", "CEGI"):
            batch[f"{after}{row}"] = f"={before}{row}+1"
    check(True, "batch", "Plan", batch)
    for i in range(1500):
        check(True, "set", "Plan", "A386", -i)
        check(-i + 4, "get", "Plan", "I386")
    seconds = perf_counter() - start
    print(f"{len(batch)} cells, 1500 edit/read pairs including launch in {seconds:.3f}s")
    if seconds >= 12:
        raise AssertionError("12 second interactive budget exceeded")
    check.get("Plan", I965000=5004)
    check(True, "sheet", "Deep")
    nodes = {f"A{i}": f"=A{i+1}+1" for i in range(1, 10001)}
    nodes["A10001"] = 3
    check(True, "batch", "Deep", nodes)
    check.get("Deep", A1=10003)
    check(True, "set", "Deep", "A10001", "=IFERROR(A1,7)")
    check.get("Deep", A1="#CYCLE!")
    check(True, "undo")
    check.get("Deep", A1=10003)
    # 2^500 paths share a small set of intermediate cells.
    diamond = {"B1": 5}
    for i in range(1, 501):
        diamond[f"C{i}"] = f"=B{i}+2"
        diamond[f"D{i}"] = f"=B{i}+4"
        diamond[f"B{i+1}"] = f"=AVERAGE(C{i},D{i})"
    for i in range(1, 2001):
        diamond[f"E{i}"] = "=B501+1"
    diamond["F1"] = "=SUM(E1:E2000)"
    check(True, "batch", "Deep", diamond)
    check.get("Deep", F1=3012000)
    check(True, "set", "Deep", "B1", 0)
    check.get("Deep", F1=3002000)
