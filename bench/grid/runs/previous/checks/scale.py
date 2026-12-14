import time
from client import Client


start = time.perf_counter()
with Client() as ask:
    ask("sheet","Sparse")
    cells = {}
    for row in range(1, 1_000_001, 200):
        cells[f"A{row}"] = row
        for prev, col in zip("ABCD","BCDE"):
            cells[f"{col}{row}"] = f"={prev}{row}+1"
    assert len(cells) == 25000
    ask("batch","Sparse",cells)
    for n in range(1500):
        ask("set","Sparse","A20001",n)
        ask("get","Sparse","E20001",expect=n+4)
    seconds = time.perf_counter()-start
    print(f"Startup, sparse batch and 1500 edit/read pairs: {seconds:.3f}s")
    assert seconds < 12
    ask("get","Sparse","E99801",expect=99805)
    ask("sheet","Deep")
    chain = {f"A{i}": f"=A{i+1}+1" for i in range(1, 9001)}
    chain["A9001"] = 2
    ask("batch","Deep",chain)
    ask("get","Deep","A1",expect=9002)
    for i in range(1,9001):
        ask("get","Deep",f"A{i}",expect=9003-i)
    ask("set","Deep","A9001","=IFERROR(A1,1)")
    ask("get","Deep","A1",expect="#CYCLE!")
    ask("undo")
    ask("get","Deep","A1",expect=9002)
    diamond = {"B1":"=A1"}
    for row in range(2,1002):
        diamond[f"B{row}"] = f"=(B{row-1}+C{row-1})/2"
        diamond[f"C{row}"] = f"=B{row-1}"
    diamond["C1"] = "=A1"
    diamond["D1"] = "=SUM(B1:C1001)"
    ask("batch","Deep",diamond)
    ask("get","Deep","D1",expect=9002*2002)
    ask("set","Deep","A9001",3)
    ask("get","Deep","D1",expect=9003*2002)
