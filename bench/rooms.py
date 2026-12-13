"""Independent black-box suite. Run only on trusted code in a disposable environment."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json
import re
import subprocess
import sys
import tempfile

PATH = Path(sys.argv[1]).resolve() / "rooms.py"
DAY = "2028-02-29"
results = {}


def call(*args):
    return subprocess.run([sys.executable, str(PATH), *args], cwd=root, capture_output=True,
                          encoding="utf8", errors="replace", timeout=10,
                          env={**__import__("os").environ, "PYTHONUTF8": "1"})


def book(start="10:00", end="11:00", who="Avery", room="A", date=DAY):
    return call("book", room, date, start, end, who)


def ok(tag, passed):
    results[tag] = bool(passed)


def listing(room="A", date=DAY):
    p = call("list", room, date)
    return p.stdout if p.returncode == 0 else ""


def rejected(proc):
    return proc.returncode != 0 and "Traceback" not in proc.stderr


with tempfile.TemporaryDirectory() as root:
    a = book()
    first = a.stdout.strip()
    ok("booking_id", a.returncode == 0 and first.isdigit())
    row = listing()
    ok("persistent_record", (Path(root) / "bookings.db").is_file() and
       any(all(x in line for x in [first, "Avery", "10:00", "11:00"]) for line in row.splitlines()))
    for label, start, end in [("same","10:00","11:00"),("inside","10:15","10:45"),
                              ("enclosing","09:45","11:15"),("left","09:45","10:15"),
                              ("right","10:45","11:15")]:
        ok("reject_"+label, rejected(book(start, end, "Conflict")))
    ok("unchanged_after_rejection", row == listing() and "Avery" in row)
    ok("adjacent_before", book("09:00","10:00","Blair").returncode == 0)
    ok("adjacent_after", book("11:00","12:00","Chen").returncode == 0)
    ok("independent_room", book(room="B",who="Drew").returncode == 0 and "Drew" in listing("B"))
    ok("independent_date", book(date="2028-03-01",who="Eli").returncode == 0
       and "Eli" in listing(date="2028-03-01"))
    lines = listing()
    ok("filtered", "Drew" not in lines and "Eli" not in lines and "Avery" in lines)
    ok("ordered", 0 <= lines.find("Blair") < lines.find("Avery") < lines.find("Chen"))
    ok("cancel", call("cancel", first).returncode == 0 and "Avery" not in listing())
    ok("cancel_only_target", "Chen" in listing() and "Drew" in listing("B"))
    ok("double_cancel", rejected(call("cancel", first)))
    ok("rebook", book(who="Finley").returncode == 0 and "Finley" in listing())
    ok("unknown_id", rejected(call("cancel", "999999")))
    ok("malformed_id", rejected(call("cancel", "abc")))
    ok("invalid_date", rejected(book(room="C",date="2027-02-29")))
    ok("date_format", rejected(book(room="D",date="20280229")))
    ok("time_format", rejected(book("7:00","09:00",room="E")))
    ok("invalid_hour", rejected(book("23:00","25:00",room="F")))
    ok("empty_interval", rejected(book("08:00","08:00",room="G")))
    ok("reversed", rejected(book("09:00","08:00",room="H")))
    ok("blank_room", rejected(book(room="   ")))
    ok("blank_name", rejected(book(room="I",who="   ")))
    ok("unicode_and_quotes", book(room="J",who="Zoë O'Neil").returncode == 0
       and "Zoë O'Neil" in listing("J"))
    ok("list_invalid_date", rejected(call("list","K","2028-02-31")))
    ok("list_blank_room", rejected(call("list","  ",DAY)))
    with ThreadPoolExecutor(max_workers=4) as pool:
        out = list(pool.map(lambda i: book(room="Race",who="Runner"+str(i)), range(4)))
    ok("concurrent_writers", sum(r.returncode == 0 for r in out) == 1 and
       len(re.findall(r"Runner\d",listing("Race"))) == 1 and
       all(r.returncode == 0 or rejected(r) for r in out))
print(json.dumps({"passed":sum(results.values()),"total":len(results),"checks":results},indent=2))
sys.exit(int(not all(results.values())))
