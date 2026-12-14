from client import Client

with Client() as check:
    check(True, "sheet", "Plan")
    check(True, "sheet", "plan")
    check(True, "batch", "plan", {"A1": 33, "B1": "#REF!", "C1": "#CYCLE!"})
    check(True, "batch", "Plan", {
        "A1": "=D1+1", "B1": '="价""格" & C1 & "€"', "C1": 3.0, "D1": 8,
        "A2": "=2^3^2", "B2": "=-2^2", "C2": "=2^-2", "D2": "=(-2)^2",
        "A3": "=1+2*3^2", "B3": "=+.5+3.25", "C3": "=8/4/2", "D3": "=--12-4-3",
        "A4": "=A1>C1", "B4": '="a"<>"a"', "C4": '="ab"<="az"', "D4": '=1&2+1="13"',
        "A5": "=Z1", "B5": "=Z1+D1", "C5": '=Z1&"x"', "D5": "=plan!$A$1",
        "A6": "=ifError(plan!B1,7)", "B6": "=IFERROR(#REF!,7)",
        "C6": "=IFERROR(plan!C1,7)", "D6": '="2"+2',
        "A7": '=1/0+#REF!', "B7": "=#REF!+1/0", "C7": "=IFERROR(A7,2*4)",
        "D7": "=if(1=2,#REF!,D5)",
        "A8": "=sUm(A1:D1,A1,A1,1+1)", "B8": "=min(A1:D1,A4:C4)",
        "C8": "=MAX(A1:D1)", "D8": "=COUNT(A1:D1,A4:C4,A5,plan!B1)",
        "A9": "=AVERAGE(A1:D1,A4:C4)", "B9": "=AVerage(A4:C4,Z1)",
        "C9": "=SUM(A4:C4,Z1)", "D9": "=MIN(Z1)",
        "A10": "=SUM(D6:D7,A7)", "B10": "=COUNT(A7:B7)",
        "C10": "=SUM(plan!A1:ZZZ1000000)", "D10": "=MAX(A7:B7,D6)",
        "A11": "=SUM(B6:D7)", "B11": "=8>=8", "C11": "=3<2", "D11": "=2=2",
    })
    check.get("Plan", A1=9, B1='价"格3€', C1=3, D1=8, A2=512, B2=-4, C2=.25, D2=4,
              A3=19, B3=3.75, C3=1, D3=5, A4=True, B4=False, C4=True, D4=True,
              A5=None, B5=8, C5="x", D5=33, A6="#REF!", B6=7, C6="#CYCLE!",
              D6="#VALUE!", A7="#DIV/0!", B7="#REF!", C7=8, D7=33,
              A8=40, B8=3, C8=9, D8=3, A9=20/3, B9="#DIV/0!", C9=0, D9=0,
              A10="#VALUE!", B10="#DIV/0!", C10=33, D10="#DIV/0!",
              A11="#VALUE!", B11=True, C11=False, D11=True)
    check.raw("Plan", B1='="价""格" & C1 & "€"', Z1=None)
    check(True, "batch", "Plan", {
        "E1": 0, "E2": "=IF(E1,E3,42)", "E3": "=IFERROR(E2,99)",
        "E4": "=IFERROR(E3,4)", "E5": "=SUM(E2:E4)",
        "E6": "=if(1,7,E6)", "E7": "=IFERROR(4,E7)", "E8": "=IFERROR(1/0,E8)",
        "E9": "=IFERROR(SUM(E9:E9),10)", "E10": "=IFERROR(plan!D1,77)",
    })
    check(True, "set", "plan", "D1", "=Plan!E10")
    check.get("Plan", E2=42, E3=42, E4=42, E5=126, E6=7, E7=4,
              E8="#CYCLE!", E9="#CYCLE!", E10="#CYCLE!")
    check(True, "set", "Plan", "E1", 1)
    check.get("Plan", E2="#CYCLE!", E3="#CYCLE!", E4="#CYCLE!", E5="#CYCLE!")
    check(True, "undo")
    check.get("Plan", E5=126)
    check(True, "redo")
    check.get("Plan", E5="#CYCLE!")
    check(True, "set", "Plan", "E3", 4)
    check.get("Plan", E5=12)
    check(True, "undo")
    check.get("Plan", E5="#CYCLE!")
    check(True, "redo")
    check.get("Plan", E5=12)

with Client() as check:
    check(False, "get", "Plan", "A1")
    check(True, "sheet", "Plan")
    check.get("Plan", A1=None)
