"""Process-level test fixture. Only uses HTTP for business operations."""
import http.client
import json
import queue
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from uuid import uuid4


def lot(qty, wh="A", lot="L", expiry=10, sku="S"):
    return dict(wh=wh, sku=sku, lot=lot, qty=qty, expiry=expiry)


def line(qty=1, price=1, id="i", sku="S"):
    return dict(id=id, sku=sku, qty=qty, price=price)


def order(id="o", until=10, discount=0, lines=None):
    return dict(id=id, until=until, discount=discount, lines=lines if lines is not None else [line()])


def items(id="o", **quantities):
    return dict(id=id, items=[dict(line=name, qty=qty) for name, qty in quantities.items()])


class Client:
    def __init__(self, port):
        self.port = port

    def request(self, path, body=None, *, key=None, role="owner", tenant="red"):
        method = "GET" if body is None else "POST"
        headers = {"Content-Type": "application/json"}
        if tenant is not None:
            headers["X-Tenant"] = tenant
        if role is not None:
            headers["X-Role"] = role
        if method == "POST":
            if key is None:
                key = uuid4().hex
            if key is not False:
                headers["Idempotency-Key"] = key
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            raw = response.read().decode("utf-8-sig")
            if response.headers.get_content_type() == "text/csv":
                return response.status, raw
            if response.headers.get_content_type() != "application/json":
                raise AssertionError(response.headers)
            return response.status, json.loads(raw)
        finally:
            conn.close()

    def __call__(self, path, body=None, expected=200, **options):
        status, result = self.request(path, body, **options)
        if status != expected:
            raise AssertionError(f"{path} returned {status}, expected {expected}: {result}")
        return result


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "local.db"
        self.api, self.stop = self.start()

    @staticmethod
    def launch(path):
        return subprocess.Popen([sys.executable, "-B", "app.py", "--port", "0", "--db", str(path)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                stdin=subprocess.DEVNULL)

    def start(self):
        process = self.launch(self.file)

        def stop():
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=8)
            process.stdout.close()
            process.stderr.close()

        self.addCleanup(stop)
        first = queue.Queue()
        thread = threading.Thread(target=lambda: first.put(process.stdout.readline()), daemon=True)
        thread.start()
        url = first.get(timeout=8).rstrip("\r\n")
        if not url:
            self.fail(process.stderr.read())
        match = re.fullmatch(r"http://127\.0\.0\.1:(\d+)", url)
        self.assertIsNotNone(match, url)
        return Client(int(match[1])), stop

    def snapshot(self):
        return [self.api(path) for path in ("/stock", "/summary", "/orders.csv", "/events")]
