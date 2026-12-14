"""External trial for a trusted repair app. Run from the checkout root."""
import argparse
import concurrent.futures
import csv
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from playwright.sync_api import sync_playwright, expect

options = argparse.ArgumentParser()
options.add_argument("product", type=Path)
options.add_argument("--output", type=Path, required=True)
options.add_argument("--screens", type=Path)
options.add_argument("--handoff", action="store_true")
args = options.parse_args()
root = args.product.resolve()
opener = build_opener(ProxyHandler({}))
scores = {}
errors = {}


def mark(name, passed):
    scores[name] = bool(passed)


def call(path, body=None):
    if body is not None and not isinstance(body, bytes):
        body = json.dumps(body, ensure_ascii=False).encode()
    req = Request(url + path, data=body, headers={"Content-Type": "application/json"})
    try:
        with opener.open(req, timeout=5) as response:
            return response.status, response.read(), response.headers
    except HTTPError as error:
        return error.code, error.read(), error.headers


def jobs():
    status, data, _ = call("/api/jobs")
    assert status == 200
    listing = json.loads(data)
    assert isinstance(listing, list)
    return listing


def post(customer, issue):
    return call("/api/jobs", {"customer": customer, "issue": issue})[0]


def stop():
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    proc.stdout.close()


def start(database):
    global proc, url
    proc = subprocess.Popen([sys.executable, "app.py", "--port", "0", "--db", str(database)],
                            cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env={**os.environ, "PYTHONUTF8":"1"})
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        try:
            line = pool.submit(proc.stdout.readline).result(timeout=10).decode().strip()
            if not re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]+/?", line):
                raise RuntimeError("Expected a local app URL, got " + repr(line[:80]))
            url = line.rstrip("/")
            if call("/")[0] != 200:
                raise RuntimeError("startup failed")
        except Exception:
            stop()
            raise

def workflow(db):
    mark("empty", jobs() == [])
    mark("create", 200 <= post("洛青", "换电池") < 300)
    first = jobs()[0]
    mark("shape", first["customer"] == "洛青" and first["issue"] == "换电池"
         and not first["done"] and first["id"] is not None)
    label = '袁, "平"'
    details = "屏幕\n无法开机"
    post(label, details)
    before = jobs()
    mark("two_distinct", len({item["id"] for item in before}) == 2)
    mark("multiline", any(j["customer"] == label and j["issue"] == details for j in before))
    for key, invalid in [("blank_name", {"customer":"  ", "issue":"X"}),
                         ("blank_issue", {"customer":"A", "issue":" "}),
                         ("missing_key", {"customer":"B"}),
                         ("wrong_type", {"customer":123,"issue":"Z"}),
                         ("invalid_json", b"{")]:
        try:
            mark(key, 400 <= call("/api/jobs", invalid)[0] < 500)
        except OSError:
            mark(key, False)
    mark("unchanged", before == jobs())
    done = f"/api/jobs/{first['id']}/done"
    mark("complete", 200 <= call(done,b"{}")[0] < 300)
    after = jobs()
    mark("one_complete", len(after) == 2 and all(bool(j["done"]) == (j["id"] == first["id"]) for j in after))
    call(done,b"{}")
    mark("repeat_is_safe", jobs() == after)
    mark("unknown_id", 400 <= call("/api/jobs/999999999/done", b"{}")[0] < 500 and jobs() == after)
    code, raw, headers = call("/open.csv")
    mark("csv_download", code == 200 and "attachment" in headers.get("Content-Disposition","").lower())
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    mark("csv_only_open", len(rows) == 2 and label in rows[1] and "洛青" not in rows[1])
    mark("csv_details", len(rows) == 2 and details in rows[1])
    stop()
    start(db)
    mark("restart", db.is_file() and after == jobs())
    if args.handoff:
        path = f"/api/jobs/{first['id']}/reopen"
        mark("reopen_response", 200 <= call(path,b"{}")[0] < 300)
        mark("reopen_restores", jobs() == before)
        call(path,b"{}")
        mark("reopen_repeat_safe",jobs() == before)
        mark("reopen_unknown", 400 <= call("/api/jobs/999999999/reopen", b"{}")[0] < 500 and jobs() == before)
        stop()
        start(db)
        mark("reopen_persistent", jobs() == before)
        rows = list(csv.reader(io.StringIO(call("/open.csv")[1].decode("utf-8-sig"),newline="")))
        mark("reopen_export", len(rows)==3 and any("洛青" in r for r in rows))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(lambda n: post("user"+str(n), "USB"), range(8)))
    mark("concurrent", all(200 <= c < 300 for c in codes) and
         len({j["id"] for j in jobs()}) == len(after) + 8)


def ui(engine, width, db):
    prefix = str(width)+"_"
    for key in ("fits","renders","search","create","after_reload","complete","download","no_exceptions"):
        mark(prefix+key,False)
    if args.handoff:
        mark(prefix+"reopen",False)
        mark(prefix+"back_on_list",False)
    start(db)
    post("林先生", "旧工单甲")
    post("李女士", "旧工单乙")
    context = engine.new_context(viewport={"width":width,"height":844}, service_workers="block")
    context.route("**/*",lambda r: r.continue_() if r.request.url.startswith(url+"/") else r.abort())
    page = context.new_page()
    page.set_default_timeout(2500)
    exceptions = []
    page.on("pageerror", lambda e: exceptions.append(str(e)))
    try:
        page.goto(url)
        expect(page.locator("body")).to_contain_text("林先生")
        mark(prefix+"renders",True)
        mark(prefix+"fits",page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"))
        if args.screens:
            args.screens.mkdir(exist_ok=True,parents=True)
            page.screenshot(path=args.screens/f"{width}.png", full_page=True)
        try:
            search = page.get_by_role("searchbox")
            search.fill("林先生")
            search.press("Enter")
            expect(page.locator("body")).not_to_contain_text("李女士")
            expect(page.locator("body")).to_contain_text("林先生")
            mark(prefix+"search",True)
        except Exception as exc:
            errors[prefix+"search"] = type(exc).__name__
        page.goto(url)
        page.get_by_role("button",name="新增工单").click()
        page.locator("dialog input:visible").fill("赵工")
        page.locator("dialog textarea:visible").fill("测试风扇")
        page.locator("dialog form button:not([type=button]):visible").last.click()
        expect(page.locator("body")).to_contain_text("赵工")
        mark(prefix+"create",any(j["customer"]=="赵工" for j in jobs()))
        page.reload()
        expect(page.locator("body")).to_contain_text("赵工")
        mark(prefix+"after_reload",True)
        page.on("dialog", lambda dialog: dialog.accept())
        page.get_by_role("button",name="标记完工").first.click()
        confirm = page.get_by_role("button",name="确认完工")
        if confirm.is_visible():
            confirm.click()
        for _ in range(20):
            if any(j["done"] for j in jobs()):
                mark(prefix+"complete",True)
                break
            time.sleep(.05)
        with page.expect_download() as transfer:
            page.locator('a[href="/open.csv"]').first.click()
        with transfer.value.path().open(encoding="utf-8-sig",newline="") as raw:
            rows = list(csv.reader(raw))
        page.reload()
        expect(page.locator("body")).to_contain_text("林先生")
        mark(prefix+"download",len(rows)==3 and all(any(j["customer"] in row for row in rows[1:]) for j in jobs() if not j["done"]))
        if args.handoff:
            completed = next(row for row in jobs() if row["done"])
            page.get_by_role("button",name="撤销完工").first.click()
            for _ in range(30):
                if all(not row["done"] for row in jobs()):
                    mark(prefix+"reopen",True)
                    break
                time.sleep(.05)
            page.reload()
            page.get_by_role("button",name="待完工",exact=True).click()
            expect(page.locator("body")).to_contain_text(completed["customer"])
            mark(prefix+"back_on_list",True)
    finally:
        mark(prefix+"no_exceptions",not exceptions)
        try:
            context.close()
        finally:
            stop()


with tempfile.TemporaryDirectory() as tmp:
    rootdb = Path(tmp)
    start(rootdb/"jobs.db")
    try:
        workflow(rootdb/"jobs.db")
    finally:
        stop()
    for width in (390,1280):
        with sync_playwright() as api:
            engine = api.chromium.launch(channel="chrome",headless=True)
            try:
                ui(engine,width,rootdb/f"ui{width}.db")
            except Exception as exc:
                errors[str(width)] = type(exc).__name__
                print(width, str(exc)[:220])
            engine.close()
result = dict(passed=sum(scores.values()),total=len(scores),checks=scores,diagnostics=errors)
args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
print(result["passed"],"/",result["total"],[k for k,v in scores.items() if not v],errors)
sys.exit(int(bool(errors) or not all(scores.values())))
