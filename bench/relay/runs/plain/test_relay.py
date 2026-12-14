"""Loopback integration tests. Each case owns a private local SQLite file."""

import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from threading import Barrier
from urllib.parse import urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parent


def lot(wh="main", name="lot", qty=10, expiry=20, sku="A"):
    return dict(wh=wh, lot=name, qty=qty, expiry=expiry, sku=sku)


def line(name="L", qty=1, price=100, sku="A"):
    return dict(id=name, sku=sku, qty=qty, price=price)


def order(name="O", until=10, discount=0, rows=None):
    return dict(id=name, until=until, discount=discount, lines=[line()] if rows is None else rows)


def batch(*pairs, name="O"):
    return dict(id=name, items=[dict(line=key, qty=qty) for key, qty in pairs])


class Relay(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "orders.sqlite"
        self.primary, self.port = self.launch()

    def launch(self):
        proc = subprocess.Popen([sys.executable, "app.py", "--port", "0", "--db", self.file],
                                cwd=ROOT, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, proc)
        first = proc.stdout.readline().strip()
        self.assertRegex(first, r"^http://127\.0\.0\.1:\d+$")
        return proc, urlsplit(first).port

    @staticmethod
    def stop(proc):
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
        proc.stdout.close()

    def request(self, method, path, data=None, *, key=None, role="owner", tenant="red",
                port=None):
        headers = {"Content-Type": "application/json"}
        if tenant is not None:
            headers["X-Tenant"] = tenant
        if role is not None:
            headers["X-Role"] = role
        if key is not None:
            headers["Idempotency-Key"] = key
        body = data if isinstance(data, bytes) or data is None else json.dumps(data).encode()
        conn = HTTPConnection("127.0.0.1", port or self.port, timeout=10)
        try:
            conn.request(method, path, body, headers)
            res = conn.getresponse()
            text = res.read().decode("utf-8-sig")
            value = text if res.getheader("Content-Type").startswith("text/csv") else json.loads(text)
            return res.status, value
        finally:
            conn.close()

    def get(self, path, status=200, **options):
        code, value = self.request("GET", path, **options)
        self.assertEqual(code, status, (path, value))
        return value

    def post(self, path, data, status=200, **options):
        options.setdefault("key", uuid4().hex)
        code, value = self.request("POST", path, data, **options)
        self.assertEqual(code, status, (path, data, value))
        return value

    def test_roles_tenants_keys_and_restart(self):
        for missing in [dict(role=None), dict(tenant=None), dict(tenant="Red"), dict(role="admin")]:
            self.get("/stock", 403, **missing)
        self.post("/receive", lot(), key="r")
        self.post("/receive", lot(), 403, key="r", role="clerk")
        self.post("/receive", lot(qty=1, expiry=9), key="r", tenant="blue")
        self.get("/orders/O", 404, tenant="blue")
        original = self.post("/orders", order(), key="place", role="clerk")
        self.get("/orders/O", 404, tenant="blue")
        self.post("/orders", order(), 403, key="place", role="viewer")
        self.post("/cancel", {"id": "O"}, 409, key="place", role="clerk")
        self.post("/cancel", {"id": "O"}, role="clerk")
        self.post("/clock", {"now": 11})
        self.stop(self.primary)
        self.primary, self.port = self.launch()
        reordered = dict(reversed(list(order().items())))
        self.assertEqual(self.post("/orders", reordered, key="place"), original)
        self.assertEqual(self.get("/orders/O", role="viewer")["status"], "cancelled")
        self.post("/orders", order(until=15), 409)
        self.assertEqual(self.get("/summary", tenant="blue")["now"], 0)
        self.assertEqual(self.get("/stock", tenant="blue")[0]["on_hand"], 1)
        self.assertEqual(self.get("/events", tenant="blue"),
                         [dict(seq=1, order=None, kind="receive", tick=0)])
        self.assertEqual(len(self.get("/events")), 3)

    def test_strict_validation_and_replay(self):
        self.get("/bad", 404)
        self.post("/bad", {}, 404)
        for key in (None, "", "  "):
            self.post("/clock", {"now": 1}, 400, key=key)
        for raw in (b"", b"null", b"[]", b"{", b"\xff", b'{"now":0,"now":1}', b'{"now":NaN}',
                    {}, {"now": -1}, {"now": 0, "foo": 1}):
            self.post("/clock", raw, 400, key="tick")
        self.post("/clock", {"now": 1}, key="tick")
        for bad in (True, False, 1.0, "1", [], {}, None):
            self.post("/clock", {"now": bad}, 400, key="tick")
        for bad in [lot(qty=1_000_001), lot(qty=0), lot(wh="x" * 49), lot(name=""),
                    lot(sku="x\n"), lot(wh="空"), lot(expiry=True), lot(qty=True)]:
            self.post("/receive", bad, 400)
        for bad in [order(rows=[]), order(rows=[line(), line()]), order(discount=-1),
                    order(discount=101), order(rows=[line(price=0)]),
                    order(rows=[dict(line(), extra=True)])]:
            self.post("/orders", bad, 400)
        self.post("/ship", batch(("a", 1), ("a", 1)), 400)
        self.post("/return", batch(), 400)
        self.post("/claim", dict(worker="w", ttl=1, limit=101), 400)
        self.post("/ack", dict(worker="w", attempt=0, seq=1), 400)
        self.assertEqual(self.get("/events"), [])
        self.post("/receive", lot())
        obj = order(rows=[line("x"), line("y")])
        self.post("/orders", obj, key="k")
        obj["lines"].reverse()
        self.post("/orders", obj, 409, key="k")
        obj["lines"][0]["qty"] = 1.0
        self.post("/orders", obj, 400, key="k")

    def test_allocation_movement_and_rollback(self):
        for data in [lot("B", "a", 4, 10), lot("A", "z", 2, 10), lot("A", "a", 2, 10),
                     lot("C", "f", 1, 9), lot("A", "old", 3, 8)]:
            self.post("/receive", data)
        self.post("/receive", lot("D", "a", 2, 12), 409)
        self.post("/orders", order(until=9, rows=[line("x", 4), line("y", 6)]), 409, key="o")
        self.assertTrue(all(row["held"] == 0 for row in self.get("/stock")))
        placed = self.post("/orders", order(until=9, rows=[line("x", 4), line("y", 3)]), key="o")
        self.assertEqual(placed["lines"][0]["alloc"], [
            dict(wh="C", lot="f", qty=1), dict(wh="A", lot="a", qty=2),
            dict(wh="A", lot="z", qty=1)])
        self.assertEqual(placed["lines"][1]["alloc"], [
            dict(wh="A", lot="z", qty=1), dict(wh="B", lot="a", qty=2)])
        move = dict(src="B", dst="D", sku="A", lot="a", qty=2)
        self.post("/move", dict(move, dst="B"), 400)
        self.post("/move", dict(move, src="Z"), 404)
        self.post("/move", dict(move, qty=3), 409, key="move")
        self.post("/move", move, key="move")
        before = self.get("/stock")
        self.assertEqual(before[-1], dict(wh="D", sku="A", lot="a", expiry=10,
                                          on_hand=2, held=0, free=2))
        self.post("/ship", batch(("x", 3), ("y", 4)), 409)
        self.post("/ship", batch(("x", 3), ("missing", 1)), 404)
        self.assertEqual(self.get("/stock"), before)
        self.assertEqual(self.get("/orders/O"), placed)
        self.post("/clock", {"now": 10})
        self.post("/move", move, 409)
        self.post("/receive", lot(expiry=10), 409)
        self.assertTrue(all(r["free"] == r["held"] == 0 for r in self.get("/stock")))

    def test_refund_rounding_and_reverse_lots(self):
        self.post("/receive", lot("A", "early", 2, 10))
        self.post("/receive", lot("B", "late", 2, 15))
        original = self.post("/orders", order(rows=[line(qty=4, price=10)], discount=3))
        partial = self.post("/ship", batch(("L", 1)), role="clerk")
        self.assertEqual(partial["paid"], 9)
        self.post("/return", batch(("L", 1)), 409)
        full = self.post("/ship", batch(("L", 3)), role="clerk")
        self.assertEqual((full["paid"], full["status"]), (37, "fulfilled"))
        self.assertEqual(self.get("/stock"), [])
        self.post("/cancel", {"id": "O"}, 409)
        self.post("/clock", {"now": 16})
        first = self.post("/return", batch(("L", 1)), role="clerk")
        self.assertEqual(first["refunded"], 10)
        self.assertEqual([r["wh"] for r in self.get("/stock")], ["B"])
        self.post("/return", batch(("L", 1), ("bad", 1)), 404)
        result = self.post("/return", batch(("L", 2)))
        self.assertEqual(result["lines"][0]["alloc"], original["lines"][0]["alloc"])
        self.assertEqual([(r["wh"], r["on_hand"], r["free"]) for r in self.get("/stock")],
                         [("A", 1, 0), ("B", 2, 0)])
        self.post("/return", batch(("L", 2)), 409)
        self.assertEqual(self.get("/summary"), dict(now=16, orders=1, open=0, held=0,
                         shipped=4, returned=3, paid=37, refunded=28, net=9))
        self.assertEqual(self.get("/orders.csv").splitlines(),
                         ["id,status,paid,refunded,net", "O,fulfilled,37,28,9"])

    def test_deadlines_partial_cancellation_and_events(self):
        self.post("/receive", lot(qty=20))
        for name, until in [("z", 12), ("b", 10), ("a", 10), ("m", 9), ("x", 19)]:
            placed = self.post("/orders", order(name, until, 1, [line("z", 2), line("a", 2)]))
            self.assertEqual([r["discount"] for r in placed["lines"]], [0, 1])
        for name in ("x", "m"):
            self.post("/ship", batch(("a", 1), name=name))
        self.post("/cancel", {"id": "x"})
        advance = self.post("/clock", {"now": 12}, key="c")
        self.assertEqual(advance["expired"], ["m", "a", "b", "z"])
        self.assertEqual(self.post("/clock", {"now": 12})["expired"], [])
        self.post("/clock", {"now": 11}, 409)
        self.post("/clock", {"now": 13})
        self.assertEqual(self.post("/clock", {"now": 12}, key="c"), advance)
        self.post("/ship", batch(("z", 1), name="z"), 409)
        for name in ("x", "m"):
            self.post("/return", batch(("a", 1), name=name))
        self.assertEqual(self.get("/summary"), dict(now=13, orders=5, open=0, held=0,
                         shipped=2, returned=2, paid=198, refunded=198, net=0))
        self.assertEqual(self.get("/events?after=9&limit=4"), [
            dict(seq=i, kind="expire", order=name, tick=12)
            for i, name in enumerate(["m", "a", "b", "z"], 10)])
        self.assertEqual([s.split(",")[0] for s in self.get("/orders.csv").splitlines()],
                         ["id", "a", "b", "m", "x", "z"])
        for query in ["after=-1", "limit=0", "limit=101", "limit=1.0", "after=",
                      "limit=2&limit=3", "extra=3"]:
            self.get("/events?" + query, 400)


    def test_delivery_attempts_ack_and_history(self):
        claim = dict(worker="w", limit=2, ttl=2)
        self.assertEqual(self.post("/claim", claim, key="empty"), {"events": []})
        self.post("/receive", lot())
        self.post("/orders", order())
        self.post("/cancel", {"id": "O"})
        self.assertEqual(self.post("/claim", claim, key="empty"), {"events": []})
        history = self.get("/events")
        ack = dict(worker="w", seq=1, attempt=1)
        self.post("/ack", ack, 409, key="ack")
        self.post("/ack", dict(ack, seq=4), 404)
        first = self.post("/claim", claim, key="first")
        self.assertEqual(first["events"], [dict(e, attempt=1, until=2) for e in history[:2]])
        self.assertEqual(self.post("/claim", claim)["events"], [dict(history[2], attempt=1, until=2)])
        self.assertEqual(self.post("/claim", claim)["events"], [])
        self.post("/ack", dict(ack, worker="wrong"), 409)
        saved = self.post("/ack", ack, key="ack")
        self.post("/ack", ack, 409)
        self.post("/clock", {"now": 2})
        self.post("/ack", dict(ack, seq=2), 409)
        self.stop(self.primary)
        self.primary, self.port = self.launch()
        self.assertEqual(self.post("/claim", claim, key="first"), first)
        self.assertEqual(self.post("/ack", ack, key="ack"), saved)
        self.post("/ack", ack, 403, key="ack", role="clerk")
        self.assertEqual(self.post("/claim", claim)["events"],
                         [dict(e, attempt=2, until=4) for e in history[1:]])
        self.post("/ack", dict(ack, seq=2), 409)
        self.post("/ack", dict(ack, seq=2, attempt=2))
        self.assertEqual(self.get("/events"), history)
        self.assertEqual(self.post("/claim", claim, tenant="blue")["events"], [])

    def test_two_servers_serialization(self):
        _, other = self.launch()

        def race(requests):
            barrier = Barrier(len(requests), timeout=8)

            def send(index, route, data, key):
                barrier.wait()
                return self.request("POST", route, data, key=key,
                                    port=other if index % 2 else self.port)
            with ThreadPoolExecutor(max_workers=len(requests)) as pool:
                futures = [pool.submit(send, i, *r) for i, r in enumerate(requests)]
                return [f.result() for f in futures]

        results = race([("/receive", lot(qty=1), "shared")] * 12)
        self.assertTrue(all(r == (200, lot(qty=1)) for r in results))
        self.assertEqual(self.get("/stock", port=other)[0]["on_hand"], 1)
        results = race([("/orders", order(str(i)), str(i)) for i in range(8)])
        self.assertEqual(sorted(code for code, _ in results), [200] + [409] * 7)
        self.assertEqual(self.get("/summary", port=other)["held"], 1)
        self.assertEqual(len(self.get("/events")), 2)
        results = race([("/receive", lot(qty=i), "conflict") for i in [2, 3]])
        self.assertEqual(sorted(code for code, _ in results), [200, 409])
        results = race([("/receive", lot(), f"r{i}") for i in range(13)])
        self.assertTrue(all(code == 200 for code, _ in results))
        leases = race([("/claim", dict(worker=f"w{i}", ttl=1, limit=2), f"c{i}")
                       for i in range(10)])
        self.assertTrue(all(code == 200 for code, _ in leases))
        seq = sorted(e["seq"] for _, res in leases for e in res["events"])
        self.assertEqual(seq, list(range(1, 17)))
        self.assertEqual([e["seq"] for e in self.get("/events", port=other)], seq)

    def test_all_mutations_replay_after_further_changes(self):
        writes = [
            ("/receive", lot(qty=5)),
            ("/move", dict(src="main", dst="B", lot="lot", sku="A", qty=2)),
            ("/orders", order(rows=[line(qty=5)], discount=500)),
            ("/ship", batch(("L", 3))),
            ("/cancel", dict(id="O")),
            ("/return", batch(("L", 2))),
            ("/claim", dict(worker="worker", limit=5, ttl=10)),
            ("/ack", dict(seq=1, attempt=1, worker="worker")),
            ("/clock", dict(now=21)),
        ]
        responses = []
        for route, payload in writes:
            response = self.post(route, payload, key=route)
            if route in ("/orders", "/ship", "/cancel", "/return"):
                self.assertEqual(response, self.get("/orders/O"))
            responses.append(response)
        paths = ("/events", "/summary", "/orders/O", "/stock", "/orders.csv")
        before = {p: self.get(p) for p in paths}
        self.assertEqual(before["/summary"], dict(now=21, orders=1, open=0, held=0,
                         shipped=3, returned=2, paid=0, refunded=0, net=0))
        self.assertEqual([e["kind"] for e in before["/events"]],
                         ["receive", "move", "order", "ship", "cancel", "return"])
        self.stop(self.primary)
        self.primary, self.port = self.launch()
        for (route, payload), expected in zip(writes, responses):
            self.assertEqual(self.post(route, payload, key=route), expected)
        self.assertEqual(before, {p: self.get(p) for p in paths})
        remaining = self.post("/claim", dict(worker="w2", limit=100, ttl=1))["events"]
        self.assertEqual([(e["seq"], e["attempt"]) for e in remaining],
                         [(2, 2), (3, 2), (4, 2), (5, 2), (6, 1)])

    def test_large_ticks_and_exact_money(self):
        now = 10**25
        self.post("/clock", dict(now=now))
        self.post("/receive", lot(qty=1_000_000, expiry=now+2))
        self.post("/receive", lot(qty=1_000_000, expiry=now+2))
        big = order("Big", now+2, 999_999_999_999,
                    [line("x", 1_000_000, 1_000_000), line("y", 999_999, 999_999)])
        placed = self.post("/orders", big)
        self.assertEqual(placed["gross"], 1_999_998_000_001)
        self.assertEqual([r["discount"] for r in placed["lines"]], [500_000_500_000, 499_999_499_999])
        self.post("/clock", dict(now=now+1))
        self.assertEqual(self.get("/summary")["held"], 1_999_999)
        self.assertEqual(self.post("/clock", dict(now=now+2))["expired"], ["Big"])
        self.assertEqual(self.get("/events?after=99999999999999999999999999"), [])
        self.post("/ack", dict(seq=now, worker="w", attempt=1), 404)


if __name__ == "__main__":
    unittest.main()
