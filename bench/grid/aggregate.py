"""Exploratory workload beyond the short-chain latency contract. Serial, synthetic only."""
from pathlib import Path
import json
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


def run(group, inside):
    # 24,999 inputs and one SUM. No other formulas.
    rows=12500
    values={f"A{i}":i for i in range(1,rows+1)}
    values.update({f"B{i}":i for i in range(1,rows)})
    values["C1"]=f"=SUM(A1:A{rows})"
    column="A" if inside else "B"
    commands=[["sheet","Data"],["batch","Data",values]]
    expected=[True,True]
    total=rows*(rows+1)//2
    for i in range(1,1501):
        commands.extend([["set","Data",column+str(i),i+1],["get","Data","C1"]])
        expected.extend([True,total+i if inside else total])
    stream="".join(json.dumps(c)+"\n" for c in commands)
    app=Path(__file__).resolve().parent/"runs"/group/"app.py"
    with TemporaryDirectory() as td:
        started=time.monotonic()
        try:
            p=subprocess.run([sys.executable,"-B",str(app)],cwd=td,input=stream,
                             capture_output=True,encoding="utf-8",timeout=12,
                             env={**os.environ,"PYTHONUTF8":"1"})
        except subprocess.TimeoutExpired as e:
            prefix=(e.stdout or b"").splitlines()
            return dict(status="timeout",seconds=12,complete_pairs=max(0,(len(prefix)-2)//2))
        elapsed=time.monotonic()-started
    try:
        output=[json.loads(v) for v in p.stdout.splitlines()]
    except ValueError:
        return dict(status="bad output")
    valid=not p.returncode and output==expected
    return dict(status="pass" if valid else "wrong",seconds=round(elapsed,3),
                complete_pairs=max(0,(len(output)-2)//2))


out=Path(sys.argv[1])
if out.exists():
    sys.exit("Choose a new output file")
results={}
for group in ("plain","previous","candidate"):
    results[group]={}
    for name in ("outside","inside"):
        result=run(group,name=="inside")
        print(group,name,result,flush=True)
        results[group][name]=result
        out.write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")
