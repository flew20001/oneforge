"""Clients only. Launch the documented process with an isolated local database."""
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import itertools
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from threading import Barrier, Timer
from urllib.parse import urlsplit

if not __debug__:
    raise RuntimeError("Run checks without -O")

tokens = itertools.count(1)
scratch = Path(".oneforge") / "test-data"


@contextmanager
def directory():
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        yield Path(tmp)


def launch(path):
    return subprocess.Popen([sys.executable, "app.py", "--port", "0", "--db", str(path)],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True)


@contextmanager
def server(path=None):
    if path is None:
        with directory() as folder, server(folder / "db.sqlite") as client:
            yield client
        return
    with launch(path) as process:
        timer = Timer(10, process.kill)
        timer.start()
        try:
            url = process.stdout.readline().strip()
            assert re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]*", url), repr(url)
            timer.cancel()
            yield Client(urlsplit(url).port)
        finally:
            timer.cancel()
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)


class Client:
    def __init__(self, port):
        self.port = port

    def call(self, path, body=None, *, code=200, tenant="red", role="owner", key=None):
        method = "GET" if body is None else "POST"
        headers = {"Content-Type": "application/json"}
        if tenant is not None:
            headers["X-Tenant"] = tenant
        if role is not None:
            headers["X-Role"] = role
        if body is not None and key is not False:
            headers["Idempotency-Key"] = key if key is not None else f"test-{next(tokens)}"
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body).encode()
        conn = HTTPConnection("127.0.0.1", self.port, timeout=8)
        try:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            raw = response.read().decode("utf-8-sig")
            if response.getheader("Content-Type").startswith("text/csv"):
                value = raw
            else:
                value = json.loads(raw)
            if code is None:
                return response.status, value
            assert response.status == code, (path, code, response.status, value)
            return value
        finally:
            conn.close()

    def snapshot(self, *ids):
        return [self.call(route) for route in (
            "/stock", "/events", "/summary", "/orders.csv", *(f"/orders/{i}" for i in ids))]


def parallel(*actions):
    barrier = Barrier(len(actions))

    def execute(fn):
        barrier.wait(timeout=5)
        return fn()

    with ThreadPoolExecutor(len(actions)) as pool:
        return list(pool.map(execute, actions))


def stock(qty, wh="A", lot="lot", expiry=10, sku="s"):
    return dict(wh=wh, sku=sku, lot=lot, qty=qty, expiry=expiry)


def line(qty, id="L", price=10, sku="s"):
    return dict(id=id, sku=sku, qty=qty, price=price)


def order(id, qty=1, until=10, discount=0, lines=None):
    return dict(id=id, until=until, discount=discount, lines=lines or [line(qty)])


def items(id, *pairs):
    return dict(id=id, items=[dict(line=name, qty=qty) for name, qty in pairs])
