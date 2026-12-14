from support import directory, items, order, parallel, server, stock


with directory() as folder:
    path = folder / "shared.sqlite"
    with server(path) as a, server(path) as b:
        assert a.port != b.port
        calls = [lambda c=c: c.call("/receive", stock(3), key="same") for c in (a, b) * 3]
        replies = parallel(*calls)
        assert all(result == replies[0] for result in replies)
        assert a.call("/stock")[0]["on_hand"] == 3
        assert len(b.call("/events")) == 1
        operations = parallel(
            lambda: a.call("/orders", order("redA", 3), code=None),
            lambda: b.call("/orders", order("redB", 3), code=None))
        assert sorted(code for code, _ in operations) == [200, 409]
        winner, = [v["id"] for code, v in operations if code == 200]
        assert a.call("/summary")["held"] == 3
        assert b.call("/stock")[0]["free"] == 0
        attempts = parallel(
            lambda: a.call("/ship", items(winner, ("L", 2)), code=None),
            lambda: b.call("/ship", items(winner, ("L", 2)), code=None))
        assert sorted(code for code, _ in attempts) == [200, 409]
        assert a.call("/summary")["shipped"] == 2
        outcomes = parallel(
            lambda: a.call("/cancel", dict(id=winner), code=None),
            lambda: b.call("/clock", dict(now=10), code=None))
        assert outcomes[1][0] == 200
        if outcomes[0][0] == 200:
            assert outcomes[1][1]["expired"] == []
            state = "cancelled"
        else:
            assert outcomes[0][0] == 409 and outcomes[1][1]["expired"] == [winner]
            state = "expired"
        assert b.call("/orders/" + winner)["status"] == state
        results = parallel(
            lambda: a.call("/return", items(winner, ("L", 2)), key="refund"),
            lambda: b.call("/return", items(winner, ("L", 2)), key="refund"))
        assert results[0] == results[1]
        assert a.call("/summary") == dict(now=10, orders=1, open=0, held=0, shipped=2,
                                          returned=2, paid=20, refunded=20, net=0)
        assert b.call("/stock")[0]["on_hand"] == 3
        assert [e["kind"] for e in a.call("/events")] == [
            "receive", "order", "ship", "cancel" if state == "cancelled" else "expire", "return"]
        first, second = parallel(
            lambda: a.call("/claim", dict(worker="alice", ttl=1, limit=3)),
            lambda: b.call("/claim", dict(worker="bob", ttl=1, limit=3)))
        groups = [[e["seq"] for e in r["events"]] for r in (first, second)]
        assert sorted(groups) == [[1, 2, 3], [4, 5]]
        assert b.call("/claim", dict(worker="bob", ttl=2, limit=2))["events"] == []
        lease = dict(worker="alice", seq=groups[0][0], attempt=1)
        acks = parallel(lambda: a.call("/ack", lease, code=None),
                        lambda: b.call("/ack", lease, code=None))
        assert sorted(code for code, _ in acks) == [200, 409]
        a.call("/clock", {"now": 11})
        again = b.call("/claim", dict(worker="bob", ttl=1, limit=100))
        assert [e["seq"] for e in again["events"]] == sorted(set(range(1, 6)) - {lease["seq"]})
        assert all(e["attempt"] == 2 for e in again["events"])
        assert a.snapshot(winner) == b.snapshot(winner)
print("Two real processes serialized retries, holds, ships, closure, returns, claims and acks")
