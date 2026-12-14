"""Exploratory workload beyond the short-chain latency contract. Serial, synthetic only."""
from pathlib import Path
import json
import os
import sys
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/oneforge/skills/oneforge/scripts'))
from oneforge_budget import measure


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
        try:
            p,elapsed=measure([sys.executable,"-B",str(app)],stream.encode(),seconds=12,
                              cwd=td,env={**os.environ,"PYTHONUTF8":"1"})
        except TimeoutError:
            return dict(status="timeout",budget=12)
    try:
        output=[json.loads(v) for v in p.stdout.splitlines()]
    except ValueError:
        return dict(status="bad output")
    valid=not p.returncode and output==expected
    return dict(status="pass" if valid else "wrong",seconds=round(elapsed,3),
                complete_pairs=max(0,(len(output)-2)//2))


def main():
    out=Path(sys.argv[1])
    if out.exists():
        sys.exit("Choose a new output file")
    groups = ("tuned-native","tuned-plugin") if "--tuned" in sys.argv[2:] else ("plain","previous","candidate")
    rounds = 8 if "--series" in sys.argv[2:] else 1
    if rounds > 1 and "--tuned" not in sys.argv[2:]:
        sys.exit("Series requires --tuned")
    data=[]
    for index in range(rounds):
        results={}
        for group in (groups if index%2==0 else groups[::-1]):
            results[group]={}
            for name in ("outside","inside"):
                result=run(group,name=="inside")
                print(index+1,group,name,result,flush=True)
                results[group][name]=result
        data.append(results)
        out.write_text(json.dumps(data if rounds>1 else data[0],indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
