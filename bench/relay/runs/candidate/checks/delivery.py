from support import directory, items, order, server, stock


def lease(worker, limit=2, ttl=2):
    return dict(worker=worker, limit=limit, ttl=ttl)


def ack(worker, seq, attempt=1):
    return dict(worker=worker, seq=seq, attempt=attempt)


with directory() as folder:
    path = folder / "events.db"
    with server(path) as s:
        q = s.call
        assert q("/claim", lease("Y"), key="empty") == {"events": []}
        q("/receive", stock(10))
        q("/clock", {"now": 2})
        for key, until in [("z", 10), ("b", 8), ("a", 8), ("Z", 10)]:
            q("/orders", order(key, 2, until))
        ship = q("/ship", items("b", ("L", 1)), key="first")
        q("/ack", ack("A", 7), code=404)
        q("/ack", ack("A", 1), code=409)
        first = q("/claim", lease("A"), key="first-lease")
        assert first == {"events": [
            dict(seq=1, kind="receive", order=None, tick=0, attempt=1, until=4),
            dict(seq=2, kind="order", order="z", tick=2, attempt=1, until=4)]}
        assert [r["seq"] for r in q("/claim", lease("A", 4, 20))["events"]] == [3, 4, 5, 6]
        assert q("/claim", lease("Y")) == {"events": []}
        q("/ack", ack("B", 1), code=409, key="ack")
        ok = q("/ack", ack("A", 1), key="ack")
        q("/ack", ack("A", 1), code=409)
        assert q("/clock", dict(now=4))["expired"] == []
        q("/ack", ack("A", 2), code=409)
    with server(path) as s:
        q = s.call
        assert q("/claim", lease("Y"), key="empty") == {"events": []}
        assert q("/ack", ack("A", 1), key="ack") == ok
        assert q("/claim", lease("A"), key="first-lease") == first
        assert q("/claim", lease("B")) == {"events": [
            dict(seq=2, kind="order", order="z", tick=2, attempt=2, until=6)]}
        q("/ack", ack("A", 2), code=409)
        q("/ack", ack("B", 2), code=409)
        q("/ack", ack("B", 2, 2))
        assert q("/claim", lease("Y")) == {"events": []}
        expiry = q("/clock", dict(now=10), key="deadline")
        assert expiry == dict(now=10, expired=["a", "b", "Z", "z"])
        assert q("/clock", dict(now=10)) == dict(now=10, expired=[])
        before = s.snapshot("b")
        q("/clock", dict(now=9), code=409)
        q("/ship", items("z", ("L", 1)), code=409)
        q("/receive", stock(1), code=409)
        q("/move", dict(src="A", dst="B", sku="s", lot="lot", qty=1), code=409)
        assert before == s.snapshot("b")
        assert q("/stock") == [dict(wh="A", lot="lot", sku="s", expiry=10, on_hand=9, free=0, held=0)]
        assert q("/events?after=6&limit=4") == [
            dict(seq=i, kind="expire", order=name, tick=10)
            for i, name in enumerate(["a", "b", "Z", "z"], 7)]
        assert q("/events?after=7&limit=1")[0]["order"] == "b"
        assert q("/events?after=10") == []
        restored = q("/return", items("b", ("L", 1)))
        assert restored["status"] == "expired" and restored["refunded"] == 10
        assert q("/stock")[0]["free"] == 0 and q("/stock")[0]["on_hand"] == 10
        assert q("/summary") == dict(now=10, open=0, orders=4, held=0, shipped=1,
                                      returned=1, paid=10, refunded=10, net=0)
        history = q("/events")
        assert [e["seq"] for e in history] == list(range(1, 12))
        assert q("/claim", lease("Y", 100), tenant="blue") == {"events": []}
        q("/ack", ack("B", 2, 2), tenant="blue", code=404)
        q("/clock", {"now": 2**64})
    with server(path) as s:
        q = s.call
        before = s.snapshot("b")
        assert q("/clock", dict(now=10), key="deadline") == expiry
        assert q("/ship", items("b", ("L", 1)), key="first") == ship
        assert before == s.snapshot("b")
        leases = q("/claim", lease("B", 100))["events"]
        assert [r["seq"] for r in leases] == list(range(3, 12))
        assert [r["attempt"] for r in leases] == [2]*4 + [1]*5
        assert leases[0]["until"] == 2**64 + 2
        assert history == q("/events")

print("Deadline order, expiry restoration, leases, acknowledgment and two restarts passed")
