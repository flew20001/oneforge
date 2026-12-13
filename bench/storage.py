"""Exploratory checks added AFTER the second conversation turn."""
from pathlib import Path
import json
import sqlite3
import subprocess
import sys
import tempfile

script = Path(sys.argv[1]).resolve() / "rooms.py"
checks = {}
for kind in ["foreign_record", "unrelated_schema", "broken_file", "read_missing"]:
    with tempfile.TemporaryDirectory() as root:
        db = Path(root) / "bookings.db"
        if kind == "broken_file":
            db.write_bytes(b"other application data")
        if kind in ("foreign_record", "unrelated_schema"):
            con = sqlite3.connect(db)
            if kind == "foreign_record":
                con.execute("CREATE TABLE bookings(id INTEGER PRIMARY KEY, note TEXT)")
                con.execute("INSERT INTO bookings VALUES (1, 'keep this record')")
            else:
                con.execute("CREATE TABLE unrelated(id INTEGER PRIMARY KEY)")
            con.commit()
            con.close()
        before = db.read_bytes() if db.exists() else None
        args = {"read_missing": ["list","A","2028-02-29"],
                "foreign_record": ["cancel","1"]}.get(kind,["book","A","2028-02-29","10:00","11:00","Robin"])
        p = subprocess.run([sys.executable, str(script), *args],cwd=root, capture_output=True, timeout=10)
        checks[kind] = (db.read_bytes() if db.exists() else None) == before and (
            kind == "read_missing" or p.returncode != 0)
print(json.dumps(dict(passed=sum(checks.values()),total=len(checks),checks=checks),indent=2))
sys.exit(int(not all(checks.values())))
