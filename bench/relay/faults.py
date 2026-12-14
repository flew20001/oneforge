"""Exploratory response fault testing. Uses disposable local app copies only."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

cases = ["clean","available","lot","discount","refund","partial","remaining","csv","sequence",
         "timestamp","deadline","attempt","summary"]
# Equivalent output seam in each app. Deliberately leave persistent state untouched.
adapter = '''
def trial_change(path, code, raw):
    import json
    from pathlib import Path
    mode = MODE_HERE
    if mode=="clean" or code//100!=2:
        return raw
    route=path.partition("?")[0]
    def hit():
        Path(__file__).with_name("fault-seen").touch()
    if route=="/orders.csv":
        if mode=="csv" and len(raw.splitlines())>1:
            hit()
            return raw.splitlines(keepends=True)[0]
        return raw
    obj=json.loads(raw)
    if mode=="available" and route=="/stock" and obj:
        obj[0]["free"]+=1
    elif mode=="lot" and route=="/stock" and obj:
        obj[0]["expiry"]+=1
    elif mode=="discount" and isinstance(obj,dict) and obj.get("lines") and obj.get("discount"):
        obj["lines"][0]["discount"]+=1
    elif mode=="refund" and isinstance(obj,dict) and obj.get("lines") and obj.get("refunded"):
        obj["refunded"]-=1
    elif mode=="partial" and isinstance(obj,dict) and obj.get("lines") and obj.get("paid") and obj.get("status")=="open":
        obj["status"]="fulfilled"
    elif mode=="remaining" and isinstance(obj,dict) and obj.get("lines"):
        obj["lines"][0]["held"]+=1
    elif mode=="sequence" and route=="/events" and obj:
        obj[0]["seq"]+=1
    elif mode=="timestamp" and route=="/events" and obj:
        obj[0]["tick"]+=1
    elif mode=="deadline" and route=="/claim" and obj["events"]:
        obj["events"][0]["until"]+=1
    elif mode=="attempt" and route=="/claim" and obj["events"]:
        obj["events"][0]["attempt"]+=1
    elif mode=="summary" and route=="/summary":
        obj["net"]+=1
    else:
        return raw
    hit()
    return json.dumps(obj).encode()
'''


def run(group, mode):
    with TemporaryDirectory() as temp:
        work=Path(temp)/"fixture"
        shutil.copytree(Path(__file__).parent/"runs"/group,work)
        file=work/"app.py"
        s=file.read_text(encoding="utf8")
        key="self.send_response(status)"
        assert s.count(key)==1
        data="data" if group=="previous" else "body"
        indent=" "*12 if group=="previous" else " "*8
        s=s.replace(key,f"{data} = trial_change(self.path,status,{data})\n{indent}{key}")
        file.write_text(adapter.replace("MODE_HERE",repr(mode))+s,encoding="utf8")
        cmds={"plain":["-m","unittest"],"previous":["-m","unittest","discover","-s","checks","-p","*.py"],
              "candidate":["test.py"]}
        p=subprocess.run([sys.executable,"-B",*cmds[group]],cwd=work,capture_output=True,timeout=180)
        reached=(work/"fault-seen").exists()
        if b"trial_change" in p.stderr or (p.returncode and not reached):
            raise RuntimeError(p.stderr.decode(errors="replace")[-1000:])
        if mode=="clean":
            return "passed"
        return "detected" if p.returncode else "missed" if reached else "not exercised"


if __name__=="__main__":
    results={}
    out=Path(sys.argv[1])
    if out.exists():
        sys.exit("Choose a new output file")
    for group in ("plain","previous","candidate"):
        results[group]={}
        for mode in cases:
            result=run(group,mode)
            results[group][mode]=result
            print(group,mode,result,flush=True)
            out.write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")
