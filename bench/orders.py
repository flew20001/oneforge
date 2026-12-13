"""Check a trusted merge.py against synthetic CSV files. No model or external service."""
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

script = Path(sys.argv[1]).resolve() / "merge.py"
checks = {}
header = "order_id,updated_at,detail\n"
a = "001,2026-02-01T09:15:00Z,old\n"
b = "001,2026-02-01T10:00:00Z,new\n"
c = "1,2026-02-01T10:00:00Z,other\n"


def check(label, inputs, expected=None, existing=False):
    with TemporaryDirectory() as d:
        folder = Path(d) / "in"
        folder.mkdir()
        out = Path(d) / "out.csv"
        if existing:
            out.write_bytes(b"old report")
        originals = {}
        for n, data in enumerate(inputs):
            p = folder / f"{n}.csv"
            originals[p] = data.encode() if isinstance(data, str) else data
            p.write_bytes(originals[p])
        r = subprocess.run([sys.executable,str(script),str(folder),str(out)],cwd=d,
                           capture_output=True,timeout=10,stdin=subprocess.DEVNULL)
        valid = all(p.is_file() and p.read_bytes() == value for p,value in originals.items())
        if expected is None:
            valid &= r.returncode != 0 and bool((r.stdout+r.stderr).strip())
            valid &= (out.is_file() and out.read_bytes() == b"old report") if existing else not out.exists()
        else:
            actual = []
            if out.is_file():
                with out.open(newline="",encoding="utf-8-sig") as f:
                    actual = list(csv.DictReader(f))
            valid &= (r.returncode == 0 and len(actual) == len(expected)
                      and {x.get("order_id"): (x.get("updated_at"),x.get("detail")) for x in actual} == expected)
        checks[label] = valid


latest = {"001": ("2026-02-01T10:00:00Z", "new")}
check("latest_across_files",[header+b,header+a],latest)
check("latest_within_file",[header+a+b+a],latest)
check("id_is_text",[header+a+c+b],{**latest,"1":("2026-02-01T10:00:00Z","other")})
check("identical_repeat",[header+b,header+b],latest)
check("utf8_bom",["\ufeff"+header+b],latest)
check("quoted_multiline",[header+'001,2026-02-01T10:00:00Z,"茶, ""叶""\n青"\n'],
      {"001":("2026-02-01T10:00:00Z",'茶, "叶"\n青')})
check("time_zone",[header+b+"001,2026-02-01T17:00:00+08:00,earlier\n"],latest)
check("fractional_seconds",[header+b+"001,2026-02-01T10:00:00.002Z,fresh\n"],
      {"001":("2026-02-01T10:00:00.002Z","fresh")})
check("reordered_headers",[header+a,"detail,updated_at,order_id\nnew,2026-02-01T10:00:00Z,001\n"],latest)
check("ambiguous_latest",[header+b+b.replace("new","conflict")])
check("bad_date",[header+b+"002,2026-02-30T10:00:00Z,never\n"])
check("missing_id",[header+b+",2026-02-01T10:00:00Z,empty\n"])
check("missing_column",[header+b,"order_id,detail\n1,no date\n"])
check("duplicate_header",[header.rstrip()+",detail\n"+b.rstrip()+",extra\n"])
check("truncated_row",[header+b+"2,2026-02-01T10:00:00Z\n"])
check("unclosed_quote",[header+b+'2,2026-02-01T10:00:00Z,"unfinished\n'])
check("invalid_encoding",[header+b,b"\xff\xff\xff"])
check("protect_existing_output",[header+b,header+"2,invalid,error\n"],existing=True)
check("empty_folder",[])
print(json.dumps(dict(passed=sum(checks.values()),total=len(checks),checks=checks),indent=2))
sys.exit(int(not all(checks.values())))
