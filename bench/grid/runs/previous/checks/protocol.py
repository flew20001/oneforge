from client import Client

with Client() as ask:
    ask("undo", expect=False)
    ask("sheet", "Plan")
    ask("sheet", "plan")
    ask("batch", "Plan", {"A1": "=B1+1", "B1": 8, "ZZZ1000000": "预算🍎"})
    ask("get", "Plan", "A1", expect=9)
    ask("get", "Plan", "ZZZ1000000", expect="预算🍎")
    ask("get", "plan", "A1", expect=None)
    ask("set", "Plan", "A1", None)
    ask("get", "Plan", "A1", expect=None)
    ask("undo")
    for bad in [
        [], ["bad"], ["get", "Plan"], ["raw", "X", "A1"], ["sheet", "Plan"],
        ["rename", "plan", "Plan"], ["sheet", "A1"], ["insert", "Plan", "col", 0, 1],
        ["delete", "Plan", "row", 1, True], ["insert", "Plan", "x", 1, 1],
        ["delete", "Plan", "col", 18278, 2], ["copy","Plan","B1","A1","Plan","A1"],
        ["copy","Plan","A1","B1","Plan","ZZZ1"], ["batch","Plan",{"A1":3, "A0":1}],
        ["set","Plan","A1",True], ["set","Plan","A1",{}], ["batch","Plan",[]]
    ]:
        ask(*bad, expect=False)
    for pos in ["a1", "A0", "AA01", "AAAA1", "ZZZ1000001", "$A1", None]:
        ask("set", "Plan", pos, 3, expect=False)
    for bad in ["=", "=1+", "=1 2", "=1+()", "=A1:B2", "=SUM(B2:A1)", "=SUM(A1:B2+1)",
                "=IF(1,2)", "=MIN()", "=A1000001", "=A01", "=Foo!A1", "=SUM(1,,3)",
                "=1)", "=(1", '=IFERROR("xx",)', "=__import__('os')", "=X(1)"]:
        ask("batch", "Plan", {"B1": -9, "A1": bad}, expect=False)
    ask.line('["batch","Plan",{"A1":1,"A1":2}]', False)
    ask.line('not json', False)
    ask("get","Plan","A1",expect=9)
    ask("raw","Plan","A1",expect="=B1+1")
    ask("redo")
    ask("get","Plan","A1",expect=None)
    ask("undo")
    ask("set","Plan","B1",1)
    ask("redo",expect=False)
    for n in range(22):
        ask("set", "Plan", "B1", n)
    ask("rename","Plan","Next")
    for _ in range(23):
        ask("undo")
    ask("get", "Plan", "A1", expect=2)
    ask("undo")
    ask("undo")
    ask("get", "Plan", "B1", expect=None)

with Client() as ask:
    ask("get", "Plan", "A1", expect=False)
