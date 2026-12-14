"""Supplemental high-volume diagnostic, separate from the frozen 100 points."""
import argparse
import concurrent.futures as cf
import csv
import io
import itertools
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

cli=argparse.ArgumentParser()
cli.add_argument("product",type=Path)
cli.add_argument("output",type=Path)
args=cli.parse_args()
results={}
counter=itertools.count()
notes={}
processes=[]


def start():
    p=subprocess.Popen([sys.executable,"-B","app.py","--port","0","--db",str(db)],
                       cwd=args.product,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    processes.append(p)
    with cf.ThreadPoolExecutor(1) as pool:
        try:
            url=pool.submit(p.stdout.readline).result(timeout=10).decode().strip().rstrip("/")
            if not re.fullmatch(r"http://127\.0\.0\.1:\d+",url):
                raise RuntimeError("invalid startup")
            return url
        except Exception:
            close()
            raise


def close():
    while processes:
        p=processes.pop()
        p.terminate()
        try:
            p.wait(timeout=4)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        p.stdout.close()


def send(route, data=None, *, key=None, target=None, expect=None):
    headers={"X-Tenant":"red","X-Role":"owner","Content-Type":"application/json",
             "Idempotency-Key":key or f"key-{next(counter)}"}
    body=json.dumps(data).encode() if data is not None else None
    req=Request((target or base)+"/"+route,body,headers)
    try:
        response=build_opener(ProxyHandler({})).open(req,timeout=30)
    except HTTPError as e:
        response=e
    with response:
        if expect is not None:
            return response.code==expect
        if not 200<=response.code<300:
            raise RuntimeError(f"{route} HTTP {response.code}")
        if route=="orders.csv":
            return list(csv.reader(io.StringIO(response.read().decode("utf-8-sig"))))
        return json.load(response)


def bulk():
    n=1200
    send("receive",dict(wh="w",sku="S",lot="a",qty=1000000,expiry=99))
    send("receive",dict(wh="w",sku="S",lot="b",qty=200000,expiry=99))
    lines=[dict(id=f"L{i:04}",sku="S",qty=1000,price=1000000) for i in reversed(range(n))]
    order=dict(id="BULK",discount=601,until=99,lines=lines)
    initial=send("orders",order,key="bulk")
    results["1200 lines and exact allocation"]=(
        len(initial["lines"])==n and initial["gross"]==1200000000000 and
        all(x["id"]==y["id"] and x["discount"]==int(int(x["id"][1:])<601)
            for x,y in zip(initial["lines"],lines)))
    batch=[dict(line=x["id"],qty=999) for x in lines]
    bad=batch[:-1]+[dict(line="L0000",qty=1001)]
    before=send("summary")
    results["last line fails atomically"]=(send("ship",dict(id="BULK",items=bad),expect=409) and
        send("summary")==before and send("orders/BULK")==initial)
    send("ship",dict(id="BULK",items=batch))
    send("cancel",dict(id="BULK"))
    send("return",dict(id="BULK",items=batch))
    results["bulk reversal"]=(send("summary")["net"]==0 and
        sum(r["free"] for r in send("stock"))==1200000 and send("orders",order,key="bulk")==initial)


def backlog():
    other=start()
    send("receive",dict(wh="w",sku="S",lot="x",qty=120,expiry=20))

    def create(i):
        send("orders",dict(id=f"O{i:03}",until=10+i%3,discount=0,
             lines=[dict(id="item",sku="S",qty=1,price=5)]),target=base if i%2 else other)
    with cf.ThreadPoolExecutor(8) as pool:
        list(pool.map(create,range(120)))
    results["120 competing writes"]=(send("summary")["held"]==120 and len(send("orders.csv"))==121)
    expired=send("clock",{"now":12})["expired"]
    expected=[f"O{i:03}" for i in sorted(range(120),key=lambda i:(i%3,i))]
    results["120 automatic transitions"]=(expired==expected and send("stock")[0]["free"]==120)
    events=[]
    for page in range(3):
        events+=send(f"events?after={page*100}&limit=100")
    results["241 events across pages"]=([item["seq"] for item in events]==list(range(1,242)) and
        [item["order"] for item in events if item["kind"]=="expire"]==expected)
    def claim(i):
        return send("claim",dict(worker=f"W{i}",limit=40,ttl=3),target=base if i%2 else other)["events"]
    with cf.ThreadPoolExecutor(8) as pool:
        batches=list(pool.map(claim,range(8)))
    results["parallel delivery"]=(sorted(v["seq"] for b in batches for v in b)==list(range(1,242)) and
        max(map(len,batches))<=40)


def precision():
    # Equal line gross, near full discount. Lexical ID breaks the tie.
    lines=[dict(id="z",sku="S",price=1000000,qty=999999),
           dict(id="a",sku="S",price=999999,qty=1000000)]
    for i in range(2):
        send("receive",dict(wh="w",sku="S",lot=f"lot{i}",qty=1000000,expiry=300))
    g=999999000000
    obj=send("orders",dict(id="near",until=299,discount=2*g-1,lines=lines))
    results["large equal remainders"]=[r["discount"] for r in obj["lines"]]==[g-1,g]
    send("ship",dict(id="near",items=[dict(line="z",qty=999998)]))
    results["last cent pending"]=send("summary")["paid"]==0
    send("ship",dict(id="near",items=[dict(line="z",qty=1),dict(line="a",qty=1000000)]))
    send("return",dict(id="near",items=[dict(line="z",qty=1)]))
    obj=send("summary")
    results["exact cent refunded"]=obj["paid"]==obj["refunded"]==1 and obj["net"]==0


for test in (bulk,backlog,precision):
    with tempfile.TemporaryDirectory() as td:
        db=Path(td)/"scale.sqlite"
        try:
            base=start()
            test()
        except Exception as e:
            notes[test.__name__]=str(e)[:120] if type(e)==RuntimeError else type(e).__name__
        finally:
            close()
payload=dict(passed=sum(results.values()),total=10,checks=results,
             unreached=10-len(results),diagnostics=notes)
args.output.write_text(json.dumps(payload,indent=2)+"\n",encoding="utf8")
print(json.dumps(payload),flush=True)
sys.exit(int(payload["passed"]!=10))
