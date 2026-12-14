from client import Client

with Client() as ask:
    ask("sheet", "P")
    ask("batch", "P", {"A1": 3, "A2": "text", "A3": "=1=1", "B1": "=1/0",
                       "B2": "=#REF!", "C1": "#REF!", "C2": "=A4"})
    cases = [
        ("-2^2", -4), ("2^-2", .25), ("2^3^2", 512), ("1+2*3^2", 19),
        ("10-3-2", 5), ("6/2*4", 12), ("+(-.5)+1.25", .75),
        ('"a""b"&A4&(6/2)', 'a"b3'), ('"a"<"b"', True),
        ('1+2&"x"="3x"', True), ("2>=2", True), ("1<>1", False),
        ("A4", None), ("C2", None), ("A4+4",4), ("-A2","#VALUE!"),
        ("IFERROR(C1,1)", "#REF!"), ("IFERROR(B2,1)", 1),
        ("IF(A3,8,D1)", 8), ("IF(0,D1,9)", 9), ("IFERROR(4,D1)", 4),
        ("B1+B2","#DIV/0!"), ("B2+B1","#REF!"), ("sum(A1:B2)", "#DIV/0!"),
        ("SUM(B2,A1:B2)", "#REF!"), ("SUM(A1:A4,A1,4,2>1)", 10),
        ("COUNT(A1:A4,A1,C1:C2)", 2), ("Min(A2:A4)",0), ("MAX(-4,-2)",-2),
        ("average(A1:A4,7)",5), ("AVERAGE(A2:A4)", "#DIV/0!"),
        ("SUM(1/0,D1)", "#CYCLE!"), ("IFERROR(D1,1)", "#CYCLE!"),
    ]
    for expression, result in cases:
        ask("set", "P", "D1", "=" + expression)
        ask("get", "P", "D1", expect=result)
    ask("batch","P",{"D1":"=IF(E1,D2,6)", "D2":"=IFERROR(D1,5)", "E1":1,
                     "D3":"=IFERROR(SUM(D1:D2),7)"})
    for flag, result in [(1, "#CYCLE!"), (0, 12)]:
        ask("set","P","E1",flag)
        ask("get","P","D3",expect=result)
    ask("undo")
    ask("get","P","D2",expect="#CYCLE!")
    ask("redo")
    ask("get","P","D1",expect=6)
