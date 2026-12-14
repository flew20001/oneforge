"""Independent checks for a trusted GridShift implementation. One new process per probe."""
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

app=Path(sys.argv[1]).resolve()/"app.py"
target=Path(sys.argv[2])
results={}
elapsed={}
issues={}


def equal(actual,want):
    if type(want) in (int,float):
        return type(actual) in (int,float) and math.isclose(actual,want,abs_tol=1e-9,rel_tol=1e-10)
    return actual == want and type(actual)==type(want)


def probe(name,commands,timeout=5):
    assert name not in group
    stream=''.join(json.dumps(cmd,ensure_ascii=False,separators=(",",":"))+"\n" for cmd,_ in commands)
    with tempfile.TemporaryDirectory() as work:
        t=time.monotonic()
        try:
            r=subprocess.run([sys.executable,"-B",str(app)],input=stream,encoding="utf8",
                             capture_output=True,cwd=work,timeout=timeout,
                             env={**os.environ,"PYTHONUTF8":"1"})
        except subprocess.TimeoutExpired:
            group[name]=False
            issues[name]="timeout"
            return
        elapsed[name]=round(time.monotonic()-t,3)
    lines=r.stdout.splitlines()
    group[name]=False
    for n,(_,want) in enumerate(commands):
        try:
            actual=json.loads(lines[n])
        except (ValueError,IndexError):
            issues[name]=f"missing or invalid output at {n+1}"
            return
        if not equal(actual,want):
            issues[name]=f"step {n+1} expected {repr(want)[:96]} got {repr(actual)[:96]}"
            return
    if r.returncode or len(lines)!=len(commands):
        issues[name]="unexpected process status or output count"
        return
    group[name]=True


P="Plan"
D="Data"
def edit(*args):
    return list(args),True
def reject(*args):
    return list(args),False
def read(addr,want,s=P):
    return ["get",s,addr],want
def raw(addr,want,s=P):
    return ["raw",s,addr],want
def put(addr,val,s=P):
    return edit("set",s,addr,val)
def batch(mapping,s=P):
    return edit("batch",s,mapping)
def op(kind,axis,n,k=1,s=P):
    return edit(kind,s,axis,n,k)
def copy(start,end,dst,to=P,src=P):
    return edit("copy",src,start,end,to,dst)
undo=edit("undo")
redo=edit("redo")
base=[edit("sheet",P),edit("sheet",D)]
def test(label,*ops):
    probe(label,base+list(ops))


group=results["expressions"]={}
def expr(name,formula,value):
    test(name,put("D1",formula),read("D1",value))
expr("power precedence","=-2^2+2^-2",-3.75)
expr("associativity","=2^3^2-9/3/3",511)
expr("space and quote",'= "A1 ""ok""" & (2*2.5) & B2','A1 "ok"5')
expr("unknown errors as values",'=IFERROR("#REF!"&"x",0)',"#REF!x")
expr("nested lazy",'=IF(3<>4,IFERROR(1/0,7),D1)',7)
test("aggregate types",batch({"A1":2,"A2":"3","A3":"=1<2","A5":"=CoUnT(A1:A4,A1,4)"}),read("A5",3))
expr("empty average","=AVERAGE(F2:G4)","#DIV/0!")
expr("concat precedence",'=1+2 & "X" = "3X"',True)
expr("reference error literal","=IFERROR(#REF!,99)",99)
test("error ordering",batch({"A2":"=1/0","B1":'="x"*2',"D2":"=SUM(A1:B2)"}),read("D2","#VALUE!"))

group=results["dependencies"]={}
test("forward graph",batch({"B1":"=A1*3","C1":"=B1+A1","A1":5}),read("C1",20),put("A1",7),read("C1",28))
test("cross sheet range",put("A1","=SUM(Data!A1:B3)"),read("A1",0),put("B2",8,D),read("A1",8),put("B2",None,D),read("A1",0))
test("lazy self",put("A1","=IF(C1, A1, 3)"),read("A1",3),put("C1",1),read("A1","#CYCLE!"),undo,read("A1",3))
test("cycle cannot hide",batch({"B1":"=IFERROR(A1,7)","A1":"=B1"}),read("B1","#CYCLE!"),read("A1","#CYCLE!"))
test("cycle recovery",batch({"A1":"=B1","B1":"=A1","C1":"=SUM(B1:B2)"}),read("C1","#CYCLE!"),put("B1",9),read("C1",9),undo,read("C1","#CYCLE!"),redo,read("C1",9))
test("inactive dependency",batch({"A1":"=IF(B1,C1,D1)","B1":0,"C1":"=A1","D1":3}),read("C1",3),put("B1",1),read("A1","#CYCLE!"),put("B1",0),read("C1",3))
test("fallback dependency",batch({"A1":"=IFERROR(6/B1,C1)","B1":2,"C1":"=A1"}),read("A1",3),put("B1",0),read("A1","#CYCLE!"),put("B1",3),read("A1",2))
test("cycle across sheets",put("A1","=Data!B1"),put("B1","=Plan!A1",D),read("A1","#CYCLE!"),put("B1",8,D),read("A1",8))
test("repeated reference",batch({"B1":"=SUM(A1:A2,A1,A1:A2)","A1":4,"A2":3}),read("B1",18),put("A2",2),read("B1",16))
test("blank then error text",put("A1","=B1"),read("A1",None),put("B1","#REF!"),put("C1",'=IFERROR(A1,"bad")'),read("C1","#REF!"))

group=results["copy"]={}
test("anchors",put("C3","=$A1 + A$1 + $A$1"),copy("C3","C3","E7"),raw("E7","=$A5 + C$1 + $A$1"))
test("qualified translation",put("B2","=SUM(Data!$A1:C$8)"),copy("B2","B2","E5"),raw("E5","=SUM(Data!$A4:F$8)"))
test("off grid",put("B2","=A1+Data!A1"),copy("B2","B2","A1"),raw("A1","=#REF!+#REF!"),read("A1","#REF!"))
test("off grid endpoint",put("B2","=SUM(Data!A1:B2)"),copy("B2","B2","A1"),raw("A1","=SUM(#REF!)"))
test("overlap",batch({"A1":5,"A2":"=A1+2","A3":"=A2*3"}),copy("A1","A3","A2"),read("A4",21),raw("A3","=A2+2"))
test("blank overwrite",batch({"A1":1,"C1":3,"C2":4,"D1":"=C2"}),copy("A1","A2","C1"),read("D1",None),undo,read("D1",4))
test("move context",put("A1",6),put("A1",13,D),put("B1","=A1+Plan!A1"),copy("B1","B1","B1",D),read("B1",19,D))
test("string boundaries",put("D4",'= "A1 ""B1""" & A1'),copy("D4","D4","E5"),raw("E5",'= "A1 ""B1""" & B2'))
test("wide columns",put("C1","=Z2+ZZ4"),copy("C1","C1","D1"),raw("D1","=AA2+AAA4"))
test("upper boundary",put("A1","=ZZZ1+A1000000"),copy("A1","A1","B2"),raw("B2","=#REF!+#REF!"))

group=results["structure"]={}
def structural(name,kind,axis,n,k,expected):
    test(name,put("A1","=sUm( Data!$C3:F$7 )"),op(kind,axis,n,k,D),raw("A1","=sUm( "+expected+" )"))
structural("at leading edge","insert","row",3,2,"Data!$C5:F$9")
structural("inside range","insert","col",6,2,"Data!$C3:H$7")
structural("truncate start","delete","row",1,4,"Data!$C1:F$3")
structural("truncate end","delete","col",5,6,"Data!$C3:D$7")
structural("single survivor","delete","col",3,3,"Data!$C3:C$7")
structural("entire range removed","delete","row",2,6,"#REF!")
test("own formula shifts",put("B3","=Data!B3+$C$2"),op("insert","row",2,2),raw("B5","=Data!B3+$C$4"),read("B3",None))
test("foreign references",put("A2","=Data!C3+Plan!C3+C3"),op("delete","col",3,1,D),raw("A2","=#REF!+Plan!C3+C3"))
test("sheet rename",put("A1",'= Data!$B2 & "Data!A1"'),edit("rename",D,"Total"),raw("A1",'= Total!$B2 & "Data!A1"'),undo,raw("A1",'= Data!$B2 & "Data!A1"'))
test("range invalidation",put("C6","=SUM(A1:A5)"),put("A3",9),read("C6",9),op("delete","row",3),read("C5",0),undo,read("C6",9))

group=results["history"]={}
test("batch rejection",put("A1",1),reject("batch",P,{"A1":4,"C1":"=1+"}),read("A1",1),undo,read("A1",None))
test("malformed formulas",*[reject("set",P,"A1",x) for x in ("=SUM(","=IF(1,2)","=1 2","=2+*3",'="bad')])
test("grid bounds",*[reject("set",P,x,1) for x in ("A0","A1000001","AAAA1","1A")])
test("copy fails atomically",put("ZZZ1",9),reject("copy",P,"A1","B1",P,"ZZZ1"),read("ZZZ1",9))
test("redo survives read",put("A1",1),put("A1",2),undo,read("A1",1),reject("sheet",P),redo,read("A1",2))
test("redo reset",put("A1",1),put("A1",2),undo,put("B1",3),reject("redo"),read("A1",1))
test("history depth",*[put("B1",n) for n in range(21)],*[undo]*20,read("B1",0),*[redo]*20,read("B1",20))
test("structural redo",put("B2",6,D),put("A1","=Data!B2"),op("delete","row",2,1,D),read("A1","#REF!"),undo,read("A1",6),redo,read("A1","#REF!"))
test("rename and copy",put("B1","=Data!A1"),edit("rename",D,"Next"),copy("B1","B1","C1"),undo,undo,raw("B1","=Data!A1"),redo,redo,raw("C1","=Next!B1"))
test("failed rename",put("A1","=Data!C3"),reject("rename",D,P),put("C3",8,D),read("A1",8))

group=results["load"]={}
def chain(n):
    return {"A1":1, **{f"A{i}":f"=A{i-1}+1" for i in range(2,n+1)}}
test("8000 deep",batch(chain(8000)),read("A8000",8000))
test("deep invalidation",batch(chain(8000)),read("A8000",8000),put("A1",3),read("A8000",8002))
test("deep cycle recovery",batch(chain(8000)),put("A1","=A8000"),read("A8000","#CYCLE!"),undo,read("A8000",8000))
test("shared diamond",batch({"A1":1,**{f"A{i}":f"=A{i-1}+A{i-1}" for i in range(2,46)}}),read("A45",2**44))
test("deep structural undo",batch(chain(8000)),op("delete","row",4000),read("A7999","#REF!"),undo,read("A8000",8000))
test("wide fan out",batch({"B1":2,**{f"A{i}":"=$B$1" for i in range(1,5001)},"C1":"=SUM(A1:A5000)"}),read("C1",10000),put("B1",3),read("C1",15000))
test("wide sparse range",batch({"A1":2,"A1000000":7,"B1":"=SUM(A1:A1000000)"}),read("B1",9),put("A33445",3),read("B1",12))
test("repeated rebind",batch({"B1":1,"C1":2}),*[x for n in range(100) for x in (put("A1","=B1" if n%2 else "=C1"),read("A1",1 if n%2 else 2))])
test("copy formulas in bulk",put("A1",1),batch({f"B{i}":f"=A{i}+1" for i in range(1,1501)}),copy("B1","B1500","C1"),read("C1500",2),read("C1",3))
cells={f"A{i}":i for i in range(1,12501)}
cells.update({f"B{i}":f"=A{i}*3" for i in range(1,12501)})
probe("interactive latency",base+[batch(cells)]+[x for i in range(1500) for x in
      (put(f"A{1+7*i}",i*5),read(f"B{1+7*i}",15*i))],timeout=12)

assert sum(map(len,results.values()))==60
score=sum(sum(g.values()) for g in results.values())
out=dict(passed=score,total=60,checks=results,issues=issues,seconds=elapsed)
target.write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
print(score,"/ 60",issues)
sys.exit(int(score!=60))
