"""External HTTP oracle for RelayOps. Run only against reviewed local app code."""
import argparse
import concurrent.futures as cf
import csv
import io
import itertools
import json
import random
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

cli = argparse.ArgumentParser()
cli.add_argument("product", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
product = args.product.resolve()
scores = {}
diagnostics = {}
counter = itertools.count()
servers = []


def start():
    proc = subprocess.Popen([sys.executable, "-B", "app.py", "--port", "0", "--db", str(db)],
                            cwd=product, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    servers.append(proc)
    with cf.ThreadPoolExecutor(1) as pool:
        try:
            url = pool.submit(proc.stdout.readline).result(timeout=10).decode().strip().rstrip("/")
            if not re.fullmatch(r"http://127\.0\.0\.1:\d+",url):
                raise RuntimeError("no startup URL")
            return url
        except Exception:
            stop()
            raise


def stop():
    while servers:
        proc = servers.pop()
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def restart():
    global base
    stop()
    base = start()


def call(path, body=None, *, key=None, role="owner", tenant="red", url=None):
    headers = {}
    if role:
        headers["X-Role"] = role
    if tenant:
        headers["X-Tenant"] = tenant
    if body is not None:
        if key is None:
            key = "req-"+str(next(counter))
        if key:
            headers["Idempotency-Key"] = key
        headers["Content-Type"] = "application/json"
        if not isinstance(body,bytes):
            body = json.dumps(body).encode()
    try:
        req = Request((url or base)+path, body, headers)
        try:
            result = build_opener(ProxyHandler({})).open(req, timeout=8)
        except HTTPError as exc:
            result = exc
        with result:
            raw = result.read()
            try:
                data = json.loads(raw) if path != "/orders.csv" else raw.decode("utf-8-sig")
            except ValueError:
                data = None
            return result.code,data
    except OSError:
        return -1,None


def ok(response):
    return 200 <= response[0] < 300


def get(path, **kwargs):
    return call(path,**kwargs)[1]


def post(path, body, **kwargs):
    return call("/"+path,body,**kwargs)


def case(label, probe):
    assert label not in current
    try:
        current[label] = bool(probe())
    except Exception as exc:
        current[label] = False
        diagnostics[group+"."+label] = type(exc).__name__


def stock(q=12,w="W",lot="L",sku="A",end=100):
    return dict(wh=w,sku=sku,lot=lot,qty=q,expiry=end)


def line(name="a",q=2,price=101,sku="A"):
    return dict(id=name,qty=q,price=price,sku=sku)


def order(name="O",lines=None,d=0,end=50):
    return dict(id=name,until=end,discount=d,lines=lines if lines is not None else [line()])


def items(name="O",q=1,l="a",more=None):
    return {"id":name,"items":[{"line":l,"qty":q}]+(more or [])}


def row(x,**expected):
    return all(k in x and x[k] == v for k,v in expected.items())


def detail(name="O"):
    return get("/orders/"+name)


def summary(**expected):
    return row(get("/summary"), **expected)


def inventory():
    return [(r["wh"],r["sku"],r["lot"],r["expiry"],r["on_hand"],r["held"],r["free"])
            for r in get("/stock")]


def history(query=""):
    return [(e["seq"],e["kind"],e["order"],e["tick"]) for e in get("/events"+query)]


def isolated():
    case("unknown tenant",lambda:call("/stock",tenant="orange")[0]==403)
    case("missing label",lambda:call("/summary",role="")[0]==403)
    case("viewer write",lambda:post("receive",stock(),role="viewer")[0]==403)
    owned=[("receive",stock()),("clock",{"now":2}),("claim",dict(worker="w",limit=2,ttl=1)),
           ("ack",dict(worker="w",seq=1,attempt=1)),("move",dict(src="W",dst="B",sku="A",lot="L",qty=1))]
    case("clerk permissions",lambda:all(post(p,b,role="clerk")[0]==403 for p,b in owned))
    post("receive",stock(),key="R")
    case("authorize before replay",lambda:post("receive",stock(),key="R",role="clerk")[0]==403)
    case("clerk workflow",lambda:all(ok(post(p,b,role="clerk")) for p,b in [
        ("orders",order()),("ship",items()),("cancel",{"id":"O"}),("return",items())]))
    case("viewer read",lambda:all(ok(call(p,role="viewer")) for p in
        ["/stock","/orders/O","/summary","/events","/orders.csv"]))
    case("hidden records",lambda:call("/orders/O",tenant="blue")[0]==404 and
         get("/events",tenant="blue")==[] and get("/stock",tenant="blue")==[])
    case("tenant scoped keys",lambda:ok(post("receive",stock(6),key="R",tenant="blue")) and
         ok(post("orders",order(),tenant="blue")) and get("/events",tenant="blue")[0]["seq"]==1)
    post("clock",{"now":60},tenant="blue")
    case("isolated clock and totals",lambda:summary(now=0,orders=1,shipped=1,returned=1) and
         row(get("/summary",tenant="blue"),now=60,orders=1,shipped=0))


def validation():
    case("empty and malformed",lambda:all(post("receive",b)[0]==400 for b in (b"",b"{",[],b"null")))
    case("key required",lambda:post("receive",stock(),key="")[0]==400)
    case("unknown fields",lambda:post("receive",dict(stock(),extra=1))[0]==400)
    case("strict integer",lambda:all(post("receive",stock(v))[0]==400 for v in (True,1.0,"2",0,-1,1000001)))
    case("identifier grammar",lambda:all(post("receive",stock(w=w))[0]==400 for w in ("","a/b","库","a"*49)))
    post("receive",stock())
    case("repeated line",lambda:post("orders",order(lines=[line(),line()]))[0]==400)
    case("discount domain",lambda:all(post("orders",order(d=d))[0]==400 for d in (203,-1,False)))
    case("clock types",lambda:all(post("clock",{"now":v})[0]==400 for v in (-1,False,1.5)))
    case("page limits",lambda:all(call("/events?"+q)[0]==400 for q in ("after=-1","limit=101","limit=0","limit=x")))
    case("no side effects",lambda:summary(orders=0,held=0,now=0) and len(history())==1 and
         inventory()==[("W","A","L",100,12,0,12)])


def replay():
    rec = post("receive",stock(),key="a")
    case("reordered object",lambda:ok(rec) and post("receive",dict(reversed(list(stock().items()))),key="a")==rec)
    case("payload mismatch",lambda:post("receive",stock(8),key="a")[0]==409)
    case("route mismatch",lambda:post("clock",{"now":1},key="a")[0]==409)
    case("failed key reusable",lambda:post("orders",order(lines=[line(q=20)]),key="b")[0]==409 and
         ok(post("orders",order("B"),key="b")))
    payload=order(lines=[line(),line("b")])
    placed=post("orders",payload,key="c")
    case("array order matters",lambda:post("orders",order(lines=payload["lines"][::-1]),key="c")[0]==409)
    shipped=post("ship",items(),key="d")
    case("boolean not one",lambda:post("ship",items(q=True),key="d")[0]==400)
    case("snapshot after ship",lambda:ok(placed) and post("orders",payload,role="clerk",key="c")==placed and
         placed[1]["paid"]==0)
    post("cancel",{"id":"O"})
    restart()
    case("restart replay",lambda:ok(shipped) and post("ship",items(),key="d")==shipped and shipped[1]["status"]=="open")
    case("no replay event",lambda:len(history())==5 and summary(orders=2,shipped=1,open=1))
    case("id never reused",lambda:post("orders",payload)[0]==409)


def allocation():
    for rec in [stock(3,"B","b",end=50),stock(2,"A","z",end=50),stock(2,"A","a",end=50),
                stock(8,"A","old",end=49),stock(1,"B","last",end=60)]:
        post("receive",rec)
    case("expiry immutable",lambda:post("receive",stock(3,"C","a",end=80))[0]==409)
    before=inventory()
    case("atomic reservation",lambda:post("orders",order(lines=[line(),line("b",sku="B")]))[0]==409
         and inventory()==before and call("/orders/O")[0]==404)
    case("ineligible lots",lambda:post("orders",order(lines=[line(q=9)]))[0]==409)
    created=post("orders",order(lines=[line("z",3),line("a",4)]))
    case("post projection",lambda:ok(created) and created[1]==detail())
    def alloc(i):
        return [(a["wh"],a["lot"],a["qty"]) for a in detail()["lines"][i]["alloc"]]
    case("FEFO ties",lambda:alloc(0)==[("A","a",2),("A","z",1)])
    case("same SKU split",lambda:alloc(1)==[("A","z",1),("B","b",3)])
    mv=dict(src="B",dst="C",sku="A",lot="b",qty=1)
    case("held cannot move",lambda:post("move",mv)[0]==409)
    case("move free",lambda:ok(post("move",dict(mv,lot="last"))))
    case("sorted physical stock",lambda:inventory()==[("A","A","a",50,2,2,0),("A","A","old",49,8,0,8),
        ("A","A","z",50,2,2,0),("B","A","b",50,3,3,0),("C","A","last",60,1,0,1)])
    case("move validation",lambda:post("move",dict(mv,dst="B"))[0]==400 and
         post("move",dict(mv,lot="none"))[0]==404 and len(history())==7)


def lifecycle():
    post("receive",stock(2,"A",end=60))
    post("receive",stock(7,"B",end=60))
    post("orders",order(lines=[line("a",5),line("b",2)]))
    before=inventory()
    case("reject repeated line",lambda:post("ship",items(more=[dict(line="a",qty=1)]))[0]==400)
    case("unknown rolls back",lambda:post("ship",items(more=[dict(line="bad",qty=1)]))[0]==404 and
         inventory()==before)
    case("overdraw rolls back",lambda:post("ship",items(more=[dict(line="b",qty=3)]))[0]==409 and
         summary(shipped=0,held=7))
    r=post("ship",items(q=4))
    case("ship allocation order",lambda:ok(r) and r[1]==detail() and inventory()==[("B","A","L",60,5,3,2)])
    case("return open forbidden",lambda:post("return",items())[0]==409)
    case("cancel remaining",lambda:ok(post("cancel",{"id":"O"})) and summary(held=0,shipped=4)
         and detail()["status"]=="cancelled")
    case("terminal immutable",lambda:post("cancel",{"id":"O"})[0]==409 and post("ship",items())[0]==409)
    case("reverse shipment",lambda:ok(post("return",items(q=2))) and inventory()==[("B","A","L",60,7,0,7)])
    case("cross lot unwind",lambda:ok(post("return",items())) and inventory()==[
        ("A","A","L",60,1,0,1),("B","A","L",60,7,0,7)])
    case("return atomically",lambda:post("return",items(more=[dict(line="b",qty=1)]))[0]==409 and
         summary(returned=3,net=101) and len(history())==7)


def money():
    post("receive",stock(40))
    post("orders",order("Z",[line("z",3,5),line("a",1,15),line("m",2,3)],5))
    def shares(name):
        return [item["discount"] for item in detail(name)["lines"]]
    case("largest remainder",lambda:shares("Z")==[2,2,1] and detail("Z")["gross"]==36)
    post("orders",order("A",[line("z",3,5),line("a",1,15)],1))
    case("tie by id",lambda:shares("A")==[0,1])
    post("ship",items("Z",1,"z"))
    case("partial floor",lambda:row(detail("Z"),paid=4,net=4,refunded=0))
    post("ship",items("Z",2,"z",[dict(line="a",qty=1),dict(line="m",qty=2)]))
    case("exact final cent",lambda:row(detail("Z"),paid=31,status="fulfilled",net=31))
    post("return",items("Z",1,"z"))
    case("unwind tail",lambda:row(detail("Z"),refunded=5,net=26))
    post("return",items("Z",1,"z",[dict(line="m",qty=1)]))
    case("successive refunds",lambda:row(detail("Z"),refunded=12,net=19))
    post("ship",items("A",1,"a"))
    case("aggregate net",lambda:summary(paid=45,refunded=12,net=33,held=3,returned=3))
    def export():
        rows=list(csv.reader(io.StringIO(get("/orders.csv"))))
        return rows==[["id","status","paid","refunded","net"],["A","open","14","0","14"],
                      ["Z","fulfilled","31","12","19"]]
    case("CSV projection",export)
    post("orders",order("free",[line()],202))
    case("free goods",lambda:ok(post("ship",items("free",2))) and row(detail("free"),paid=0,net=0))
    post("receive",stock(1000000,sku="X"))
    post("orders",order("large",[line("Z",499999,999983,"X"),line("A",500001,999979,"X")],499990499999))
    a,b=499999*999983,500001*999979
    d=499990499999
    share=d*a//(a+b)+int((d*a)%(a+b)>(d*b)%(a+b))
    case("large cents",lambda:shares("large")==[share,d-share])


def clocks():
    post("receive",stock(10,end=7))
    for name,t in [("z",6),("b",4),("a",4),("k",7)]:
        post("orders",order(name,end=t))
    post("ship",items("z"))
    case("before boundary",lambda:post("clock",{"now":3})[1]["expired"]==[] and summary(open=4))
    advance=post("clock",{"now":6},key="time")
    case("expiry order",lambda:advance[1]["expired"]==["a","b","z"] and summary(open=1,held=2,paid=101))
    case("event ticks",lambda:history("?after=6")==[(7,"expire","a",6),(8,"expire","b",6),(9,"expire","z",6)])
    case("no double expiry",lambda:post("clock",{"now":6})[1]["expired"]==[] and len(history())==9)
    case("monotonic",lambda:post("clock",{"now":5})[0]==409 and summary(now=6))
    post("clock",{"now":7})
    case("stale replay",lambda:post("clock",{"now":6},key="time")==advance and summary(now=7))
    case("late ship blocked",lambda:post("ship",items("k"))[0]==409 and detail("k")["status"]=="expired")
    case("expired return",lambda:ok(post("return",items("z"))) and
         inventory()==[("W","A","L",7,10,0,0)] and summary(net=0))
    case("expired stock blocked",lambda:post("move",dict(src="W",dst="Y",sku="A",lot="L",qty=1))[0]==409 and
         post("receive",stock(1,lot="new",end=7))[0]==409)
    case("past deadline",lambda:post("orders",order("late",end=7))[0]==409 and summary(orders=4))


def claim(worker="x",n=2,ttl=4,**kw):
    return post("claim",dict(worker=worker,limit=n,ttl=ttl),**kw)


def ack(seq=1,worker="x",attempt=1,**kw):
    return post("ack",dict(worker=worker,seq=seq,attempt=attempt),**kw)


def leases(result):
    return [(v["seq"],v["attempt"],v["until"]) for v in result[1]["events"]]


def outbox():
    post("receive",stock())
    post("orders",order())
    post("ship",items())
    post("cancel",{"id":"O"})
    case("paged history",lambda:history("?limit=2&after=1")==[(2,"order","O",0),(3,"ship","O",0)])
    a=claim(key="batch")
    case("ordered leases",lambda:leases(a)==[(1,1,4),(2,1,4)] and
         row(a[1]["events"][0],kind="receive",order=None,tick=0))
    case("same worker exclusion",lambda:leases(claim(n=4,ttl=10))==[(3,1,10),(4,1,10)])
    case("other worker excluded",lambda:leases(claim("y"))==[] and ack(worker="y")[0]==409)
    accepted=ack(key="ack")
    case("ack once",lambda:ok(accepted) and ack()[0]==409 and ack(99)[0]==404)
    restart()
    post("clock",{"now":4})
    case("lease exact deadline",lambda:ack(2)[0]==409)
    case("reclaim after restart",lambda:leases(claim())==[(2,2,8)])
    case("fencing",lambda:ack(2)[0]==409 and ok(ack(2,attempt=2)))
    case("old response replay",lambda:claim(key="batch")==a and ack(key="ack")==accepted)
    post("clock",{"now":11})
    case("history survives",lambda:leases(claim("y"))==[(3,2,15),(4,2,15)] and len(history())==4)


def races():
    other=start()
    def race(fn,n=6):
        barrier=threading.Barrier(n)
        def send(i):
            barrier.wait(10)
            return fn(i,other if i%2 else base)
        with cf.ThreadPoolExecutor(n) as pool:
            return list(pool.map(send,range(n)))
    received=race(lambda i,url:post("receive",stock(2),key="same",url=url))
    case("single receipt",lambda:all(r==received[0] and ok(r) for r in received)
         and inventory()[0][4]==2 and len(history())==1)
    placed=race(lambda i,url:post("orders",order(str(i)),url=url))
    case("one reservation",lambda:sum(map(ok,placed))==1 and sum(r[0]==409 for r in placed)==5)
    case("no oversell",lambda:summary(orders=1,held=2) and len(history())==2)
    winner=next((str(i) for i,r in enumerate(placed) if ok(r)),"0")
    outcomes=race(lambda i,url:post("ship",items(winner),key="S",url=url))
    case("ship retry",lambda:all(ok(r) and r==outcomes[0] for r in outcomes) and summary(shipped=1))
    changed=race(lambda i,url:post("cancel",{"id":winner},url=url) if i else
                 post("ship",items(winner),url=url))
    case("cancel vs fulfill",lambda:sum(map(ok,changed))==1 and all(ok(r) or r[0]==409 for r in changed)
         and summary(open=0,held=0))
    sent=detail(winner)["lines"][0]["shipped"]
    returns=race(lambda i,url:post("return",items(winner,sent),url=url))
    case("single return",lambda:sum(map(ok,returns))==1 and summary(net=0,returned=sent))
    case("physical conservation",lambda:inventory()==[("W","A","L",100,2,0,2)])
    diff=race(lambda i,url:post("receive",stock(i+1,lot="another"),url=url,key="changed"))
    case("conflicting retries",lambda:sum(map(ok,diff))==1 and sum(r[0]==409 for r in diff)==5)
    grabs=race(lambda i,url:claim("w"+str(i),n=1,url=url))
    case("concurrent claims",lambda:sorted(v[0] for r in grabs for v in leases(r))==list(range(1,7)))
    case("gapless commit log",lambda:[r[0] for r in history()]==list(range(1,7)) and leases(claim())==[])


def traces():
    # Each trace uses independent IDs. Compute expected stock from movements, not app totals.
    def journey(seed):
        rng=random.Random(seed)
        sku=f"T{seed}"
        name=f"batch{seed}"
        deadline=1000+seed*20
        sizes=[rng.randint(2,6),rng.randint(2,6),rng.randint(2,6)]
        total=sum(sizes)
        price=rng.randint(3,511)
        discount=rng.randint(1,total*price-1)
        amounts=total*price-discount
        sent=sum(sizes[:2])+1
        if seed%3==0:
            sent=total
        for i,q in enumerate(sizes):
            if not ok(post("receive",stock(q,chr(67-i),str(i),sku,deadline+i))):
                return False
        original=order(name,[line("row",total,price,sku)],discount,deadline)
        saved=post("orders",original,key=name)
        if not ok(saved):
            return False
        def verify(n,r,stage):
            obj=detail(name)
            held=total-n if stage=="open" else 0
            if not row(obj,status=stage,paid=n*amounts//total,net=(n-r)*amounts//total,
                       refunded=n*amounts//total-(n-r)*amounts//total):
                return False
            part=obj["lines"][0]
            if not row(part,held=held,shipped=n,returned=r,discount=discount):
                return False
            expect=[]
            for i,q in enumerate(sizes):
                used=max(0,min(q,n-r-sum(sizes[:i])))
                reserved=q-used if stage=="open" else 0
                physical=q-used
                free=0 if stage=="expired" and i==0 else physical-reserved
                if physical:
                    expect.append((chr(67-i),sku,str(i),deadline+i,physical,reserved,free))
            return (sorted(expect)==[v for v in inventory() if v[1]==sku] and
                    [(x["wh"],x["lot"],x["qty"]) for x in part["alloc"]]==
                    [(chr(67-i),str(i),q) for i,q in enumerate(sizes)])
        if not verify(0,0,"open"):
            return False
        n=0
        while n<sent:
            delta=min(rng.randint(1,4),sent-n)
            if not ok(post("ship",items(name,delta,"row"))):
                return False
            n+=delta
            if not verify(n,0,"fulfilled" if n==total else "open"):
                return False
        if sent==total:
            stage="fulfilled"
        elif seed%3==1:
            stage="cancelled"
            post("cancel",{"id":name})
        else:
            stage="expired"
            post("clock",{"now":deadline})
        if not verify(sent,0,stage):
            return False
        if seed in (2,6):
            restart()
        returned=0
        while returned<sent:
            delta=min(rng.randint(1,5),sent-returned)
            if not ok(post("return",items(name,delta,"row"))):
                return False
            returned+=delta
            if not verify(sent,returned,stage):
                return False
        return post("orders",original,key=name)==saved and verify(sent,sent,stage)
    for seed in range(10):
        case(f"seed {seed}",lambda:journey(seed))


for fn in (isolated,validation,replay,allocation,lifecycle,money,clocks,outbox,races,traces):
    group=fn.__name__
    scores[group]=current={}
    with tempfile.TemporaryDirectory() as td:
        db=Path(td)/"tenant.sqlite"
        try:
            base=start()
            fn()
        except Exception as exc:
            diagnostics[group]=type(exc).__name__
        finally:
            stop()
    assert len(current)<=10
    for n in range(len(current),10):
        current[f"unreached {n+1}"]=False
    print(group,sum(current.values()),"/ 10", [k for k,v in current.items() if not v],flush=True)

passed=sum(sum(x.values()) for x in scores.values())
result=dict(passed=passed,total=100,checks=scores,diagnostics=diagnostics)
args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
print("TOTAL",passed,"/ 100",diagnostics)
sys.exit(int(passed!=100))
