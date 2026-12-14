from client import Client

with Client() as check:
    check(False, "undo")
    check(False, "redo")
    check(True, "sheet", "Plan")
    check(True, "sheet", "Data")
    check(True, "batch", "Plan", {"A1": 10, "B1": "=A1+1", "ZZZ1000000": "终"})
    check(True, "set", "Plan", "A1", 21)
    check(True, "undo")
    for text in ["{", "null", "[]", "true", '{"sheet":"X"}', '["set","Plan","A1",NaN]']:
        check.line(False, text)
    for args in [
        ["sheet", "Plan"], ["sheet", 7], ["sheet", "A1"], ["sheet", ""],
        ["sheet", "a b"], ["get", "Missing", "A1"], ["set", "Plan", "A1"],
        ["set", "Plan", "A1", True], ["set", "Plan", "A1", [2]],
        ["batch", "Plan", {"A1": 44, "B1": "=D1", "C1": "=IF(0,X!A1,2)"}],
        ["batch", "Plan", {"A1": 33, "A0": 9}], ["batch", "Plan", []],
        ["batch", "Missing", {"A1": 4}], ["raw", "Plan", []],
        ["rename", "Plan", "Data"], ["rename", "X", "Y"], ["rename", "Plan", "A1"],
        ["copy", "Plan", "B1", "A1", "Data", "A1"],
        ["copy", "Plan", "A2", "A1", "Plan", "A1"],
        ["copy", "Plan", "A1", "B2", "Plan", "ZZZ1000000"],
        ["copy", "Plan", "A1", "B2", "X", "A1"],
        ["insert", "Plan", "ROW", 2, 3], ["delete", "Plan", "col", 18278, 2],
        ["insert", "Plan", "row", 0, 3], ["delete", "Plan", "col", 1, True],
        ["delete", "Plan", "col", 1, 0], ["delete", "Plan", "row", 1.0, 1],
        ["undo", "Plan"], ["redo", 1], ["other"],
    ]:
        check(False, *args)
    for loc in ["A0", "A01", "a1", "$A1", "A$1", "ZZZZ1", "A1000001", "A1 ", None, 1]:
        check(False, "set", "Plan", loc, 7)
    for formula in [
        "=", "= ", "=+", "=1+", "=1 2", "=X", "=ZZZZ1", "=A0", "=A1000001",
        "=A1:B2", "=SUM(B2:A1)", "=SUM(Data!A1:Data!B2)", "=IF(A1:B2,1,2)",
        "=SUM(A1:B2+1)", "=SUM()", "=MIN(,)", "=MAX(1,)", "=AVG(1)", "=IF(1,2)",
        "=IFERROR(1,2,3)", "=A1)", "=(A1", '="oops', "=__import__('os')",
        "=1**2", "=1..2", "=$A$", "=1==1", "=#REF", "=data!A1",
    ]:
        check(False, "set", "Plan", "A1", formula)
    check.get("Plan", A1=10, B1=11, C1=None, ZZZ1000000="终")
    check.raw("Plan", B1="=A1+1")
    check.get("Data", A1=None)
    check(True, "redo")
    check.get("Plan", B1=22)
    check(True, "undo")
    check(True, "set", "Plan", "A1", None)
    check(False, "redo")
    check.get("Plan", A1=None, B1=1)
    check(True, "undo")
    check.get("Plan", B1=11)
    for i in range(25):
        check(True, "set", "Data", "A1", i)
    check(True, "insert", "Data", "row", 1, 1)
    check.get("Data", A2=24)
    check(True, "undo")
    for i in reversed(range(25)):
        check.get("Data", A1=i)
        check(True, "undo")
    check.get("Data", A1=None)
    check(True, "undo")
    check.get("Plan", A1=None, B1=None, ZZZ1000000=None)
    check(True, "undo")
    check(False, "get", "Data", "A1")
    check(True, "undo")
    check(False, "undo")
    check(True, "redo")
    check.get("Plan", A1=None)
