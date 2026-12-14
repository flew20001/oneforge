from client import Client

with Client() as check:
    check(True, "sheet", "Plan")
    check(True, "sheet", "Other")
    check(True, "batch", "Plan", {
        "A1": 1, "A2": 2, "A3": 3, "A5": 5, "A6": 6, "B1": 4,
        "C1": "=A3", "C2": '= sUm( A1 : $B$1 , Plan!$A2 , A$3 ) & "A1" ',
        "C3": "=A1+Plan!B2+SUM(Plan!A1:B2)",
        "E2": "=A1+B1", "D1": "=A1", "ZZY10": "=SUM(Plan!Z1:ZZZ1)",
    })
    check(True, "batch", "Other", {"C4": 10, "D4": 20, "C3": 7, "B1": 99})
    check(True, "copy", "Plan", "C2", "C2", "Other", "E5")
    check.raw("Other", E5='= sUm( C4 : $B$1 , Plan!$A5 , C$3 ) & "A1" ')
    # The mixed-absolute range crosses. Bounds B1:C4 include 99, 7, 10.
    check.get("Other", E5="128A1")
    check(True, "copy", "Plan", "C3", "C3", "Other", "A1")
    check.raw("Other", A1="=#REF!+#REF!+SUM(#REF!)")
    check.get("Other", A1="#REF!")
    check(True, "copy", "Plan", "ZZY10", "ZZY10", "Other", "ZZZ10")
    check.raw("Other", ZZZ10="=SUM(#REF!)")
    check(True, "copy", "Plan", "D1", "E2", "Other", "C4")
    check.raw("Other", C4="=#REF!", D4=None, C5=None, D5="=#REF!+A4")
    check(True, "undo")
    check.get("Other", C4=10, D4=20, C5=None, D5=None, E5="128A1")
    check(True, "redo")
    check.get("Other", C4="#REF!", D4=None)
    check(True, "copy", "Plan", "A1", "A5", "Plan", "A2")
    check.get("Plan", A1=1, A2=1, A3=2, A4=3, A5=None, A6=5, C1=2)
    check.raw("Plan", C1="=A3")
    check(True, "undo")
    check.get("Plan", A1=1, A2=2, A3=3, A4=None, A5=5, A6=6, C1=3)
    check(True, "copy", "Plan", "A1", "ZZZ1000000", "Other", "A1")
    check.get("Other", A1=1, A6=6, C1=3, E5=None)
    check(True, "undo")
    check.get("Other", A1="#REF!", E5="#REF!")

with Client() as check:
    check(True, "sheet", "Data")
    check(True, "sheet", "View")
    original = '= sUm ( Data ! $B2 : C$4 , Data!$B$2 ) & "Data!B2" '
    check(True, "batch", "Data", {
        "A1": 50, "B2": 2, "B3": 3, "B4": 4, "C2": 20, "C3": 30, "C4": 40,
        "D5": "=A1+View!B1+Data!$C$4", "E5": "=SUM(B2:B4)"
    })
    check(True, "batch", "View", {
        "A1": original, "B1": 1, "C1": "=SUM(Data!$B2:C$4)",
        "D1": "=IFERROR(Data!D5,6)", "E1": "=SUM(Data!$B$2:$B$4)"
    })
    check.get("View", A1="101Data!B2", C1=99, D1=91, E1=9)
    check(True, "rename", "Data", "Next")
    check.raw("View", A1='= sUm ( Next ! $B2 : C$4 , Next!$B$2 ) & "Data!B2" ')
    check.raw("Next", D5="=A1+View!B1+Next!$C$4")
    check(False, "get", "Data", "A1")
    check(True, "insert", "Next", "row", 2, 2)
    check.raw("View", C1="=SUM(Next!$B4:C$6)", D1="=IFERROR(Next!D7,6)")
    check.raw("Next", D7="=A1+View!B1+Next!$C$6", E7="=SUM(B4:B6)")
    check(True, "insert", "Next", "col", 3, 2)
    check.raw("View", C1="=SUM(Next!$B4:E$6)", D1="=IFERROR(Next!F7,6)")
    check.get("View", C1=99, D1=91)
    check(True, "set", "Next", "D5", 100)
    check.get("View", C1=199)
    check(True, "delete", "Next", "row", 3, 2)
    check.raw("View", A1='= sUm ( Next ! $B3 : E$4 , #REF! ) & "Data!B2" ')
    check.get("View", C1=177, A1="#REF!", E1=7)
    check(True, "delete", "Next", "col", 3, 3)
    check.raw("View", C1="=SUM(Next!$B3:B$4)", D1="=IFERROR(Next!C5,6)")
    check.raw("Next", C5="=A1+View!B1+#REF!", D5="=SUM(B3:B4)")
    check.get("View", C1=7, D1=6)
    check(True, "delete", "Next", "row", 4, 1)
    check.raw("View", C1="=SUM(Next!$B3:B$3)", E1="=SUM(Next!$B$3:$B$3)")
    check.get("View", C1=3)
    check(True, "delete", "Next", "col", 2, 1)
    check.raw("View", C1="=SUM(#REF!)", E1="=SUM(#REF!)")
    check.raw("Next", C4="=SUM(#REF!)")
    check.get("View", C1="#REF!", D1=6)
    for _ in range(8):
        check(True, "undo")
    check.raw("View", A1=original)
    check.get("View", A1="101Data!B2", C1=99, D1=91, E1=9)
    check.raw("Data", D5="=A1+View!B1+Data!$C$4")
    check(False, "rename", "Data", "View")
    for _ in range(8):
        check(True, "redo")
    check.raw("View", C1="=SUM(#REF!)", E1="=SUM(#REF!)")
    check.raw("Next", C4="=SUM(#REF!)")

# Differential check. Track the individual members of a small range through
# each operation, without relying on any endpoint adjustment rules.
with Client() as check:
    check(True, "sheet", "Data")
    check(True, "sheet", "Totals")
    letters = " ABCDEFGHIJKLMNOP"
    original = {(r, c): 100 * r + c for r in range(1, 7) for c in range(1, 7)}
    check(True, "batch", "Data", {f"{letters[c]}{r}": v for (r, c), v in original.items()})
    formula = "=SuM( Data!$B2 : D$5 )"
    check(True, "set", "Totals", "A1", formula)
    members = [(r, c) for r in range(2, 6) for c in range(2, 5)]
    baseline = sum(original[p] for p in members)
    for axis in ("row", "col"):
        for op in ("insert", "delete"):
            for start in range(1, 8):
                for width in range(1, 7):
                    after = list(range(1, 7))
                    if op == "insert":
                        after[start - 1:start - 1] = [None] * width
                    else:
                        del after[start - 1:start - 1 + width]
                    indices = {old: i for i, old in enumerate(after, 1) if old}
                    survivors = {}
                    for r, c in members:
                        new = (indices.get(r), c) if axis == "row" else (r, indices.get(c))
                        if None not in new:
                            survivors[new] = original[r, c]
                    if survivors:
                        rows, cols = zip(*survivors)
                        first = f"${letters[min(cols)]}{min(rows)}"
                        last = f"{letters[max(cols)]}${max(rows)}"
                        expected = f"=SuM( Data!{first} : {last} )"
                        value = sum(survivors.values())
                    else:
                        expected, value = "=SuM( #REF! )", "#REF!"
                    check(True, op, "Data", axis, start, width)
                    check.raw("Totals", A1=expected)
                    check.get("Totals", A1=value)
                    check(True, "undo")
                    check.raw("Totals", A1=formula)
                    check.get("Totals", A1=baseline)
