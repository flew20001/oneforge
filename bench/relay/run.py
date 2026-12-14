"""Replay archived code in disposable folders. Read the code before running this."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
GROUPS=["plain","previous","candidate"]
parser=argparse.ArgumentParser()
parser.add_argument("destination",type=Path)
parser.add_argument("--only",choices=GROUPS)
parser.add_argument("--compare",action="store_true")
args=parser.parse_args()
out=args.destination.resolve()
out.mkdir(parents=True, exist_ok=True)
changed=False
for name in ([args.only] if args.only else GROUPS):
    for tag,program in [("first","check.py"),("repeat","check.py"),("scale","scale.py")]:
        target=out/f"{name}-{tag}.json"
        if target.exists():
            sys.exit(f"Refusing to overwrite {target.name}")
        with TemporaryDirectory() as td:
            working=Path(td)/"app"
            shutil.copytree(HERE/"runs"/name,working)
            print(name,tag,flush=True)
            run=subprocess.run([sys.executable,str(HERE/program),str(working),str(target)],cwd=td)
            if run.returncode not in (0,1) or not target.is_file():
                sys.exit("Harness error")
            if args.compare:
                expected=json.loads((HERE/"results"/target.name).read_bytes())
                actual=json.loads(target.read_bytes())
                changed |= actual!=expected
                print("MATCH" if actual==expected else "DIFFERS from published results",flush=True)
sys.exit(int(changed))
