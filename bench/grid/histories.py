"""Exploratory differential replay of mixed edits against a small functional graph."""
import copy
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory

app=Path(sys.argv[1]).resolve()/"app.py"
out=Path(sys.argv[2])
if out.exists():
    sys.exit("Select a new output file")


def formula(v):
    if not isinstance(v, tuple):
        return v
    def ref(i):
        return f"A{i}" if i is not None else "#REF!"
    return f"=IF(Data!$B$1,{ref(v[0])},{ref(v[1])})"


def walk(cells, row, toggle):
    seen=set()
    while row is not None:
        if row in seen:
            return "#CYCLE!"
        seen.add(row)
        value=cells.get(row)
        if not isinstance(value,tuple):
            return value
        row=value[0 if toggle else 1]
    return "#REF!"


def remap(v,transform):
    if isinstance(v,tuple):
        return tuple(transform(i) if i else None for i in v)
    return v


def script(seed):
    rng=Random(seed)
    cells={i: (rng.randint(1,48),rng.randint(1,48)) if i%4 else i for i in range(1,49)}
    toggle=0
    yield ["sheet","Plan"],True
    yield ["sheet","Data"],True
    yield ["set","Data","B1",toggle],True
    yield ["batch","Plan",{f"A{i}":formula(v) for i,v in cells.items()}],True
    for n in range(160):
        previous=cells.copy(),toggle
        i,j,k=[rng.randrange(1,49) for _ in range(3)]
        action=rng.randrange(6)
        if action==0:
            toggle=1-toggle
            cmd=["set","Data","B1",toggle]
        elif action<=2:
            value=(j,k) if action==1 else n+3
            cells[i]=value
            cmd=["set","Plan",f"A{i}",formula(value)]
        elif action==3:
            if i in cells:
                cells[j]=remap(cells[i],lambda row:row+j-i if row+j-i>0 else None)
            else:
                cells.pop(j,None)
            cmd=["copy","Plan",f"A{i}",f"A{i}","Plan",f"A{j}"]
        else:
            size=rng.randint(1,3)
            def shift(row):
                if row<i:
                    return row
                if action==4:
                    return row+size
                return row-size if row>=i+size else None
            cells={shift(row):remap(v,shift) for row,v in cells.items() if shift(row)}
            cmd=["insert" if action==4 else "delete","Plan","row",i,size]
        yield cmd,True

        def sample(state):
            mapping,flag=state
            for row in (i,j,k):
                yield ["raw","Plan",f"A{row}"],formula(mapping.get(row))
                yield ["get","Plan",f"A{row}"],walk(mapping,row,flag)

        yield from sample((cells,toggle))
        if n%8==0 and previous!=(cells,toggle):
            yield ["undo"],True
            yield from sample(previous)
            yield ["redo"],True
            yield from sample((cells,toggle))


def run(seed):
    commands=list(script(seed))
    stream="".join(json.dumps(c)+"\n" for c,_ in commands)
    with TemporaryDirectory() as td:
        try:
            p=subprocess.run([sys.executable,"-B",str(app)],cwd=td,input=stream,
                             capture_output=True,encoding="utf8",timeout=15,
                             env={**os.environ,"PYTHONUTF8":"1"})
        except subprocess.TimeoutExpired:
            return {"error":"timeout"}
    lines=p.stdout.splitlines()
    for i,(c,x) in enumerate(commands):
        try:
            got=json.loads(lines[i])
        except (IndexError,ValueError):
            return {"step":i+1,"error":"missing output"}
        if got!=x or (type(x)==bool and type(got)!=bool):
            return {"step":i+1,"command":c,"expected":x,"actual":got}
    return {} if p.returncode==0 and len(lines)==len(commands) else {"error":"process status"}


failures={}
for seed in range(20):
    err=run(seed)
    if err:
        failures[str(seed)]=err
result={"passed":20-len(failures),"total":20,"failures":failures}
out.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
print(result["passed"],"/20",list(failures.items())[:2])
