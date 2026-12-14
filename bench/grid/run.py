"""Replay all archived workbooks sequentially with a fresh output directory."""
from pathlib import Path
import json
import sys
import subprocess

here = Path(__file__).resolve().parent
out = Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=False, parents=True)
different = False
for product in ("plain","previous","candidate"):
    for which in ("first","repeat"):
        output = out / f"{product}-{which}.json"
        run = subprocess.run([sys.executable,str(here/"check.py"),str(here/"runs"/product),str(output)])
        if run.returncode not in (0,1) or not output.is_file():
            sys.exit("Trial interrupted")
        observed = json.loads(output.read_bytes())
        expected = json.loads((here/"results"/output.name).read_bytes())
        same = observed["checks"] == expected["checks"]
        different |= not same
        print(product,which,"MATCH" if same else "DIFFERENT",flush=True)
sys.exit(int(different))
