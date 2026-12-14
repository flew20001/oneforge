from support import items, line, order, server, stock


with server() as s:
    q = s.call
    empty = s.snapshot()
    for tenant, role in ((None, "clerk"), ("red", None), ("RED", "owner"), ("red", "bad")):
        q("/events", tenant=tenant, role=role, code=403)
        q("/receive", stock(1), tenant=tenant, role=role, code=403)
    q("/other", code=404)
    q("/other", {}, code=404)
    for route in ("/clock", "/receive", "/move", "/ack", "/claim"):
        q(route, {}, role="clerk", code=403)
    for route in ("/orders", "/ship", "/cancel", "/return"):
        q(route, {}, role="viewer", code=403)
    for key in (False, "", "  "):
        q("/receive", stock(1), key=key, code=400)
    for body in (b"", b"{", b'"\xff"', b"null", b"[]", {}, stock(1) | {"bad": 0},
                 stock(True), stock(1.0), stock(-1), stock(0), stock(1_000_001), stock("2"),
                 stock(1, expiry=False), stock(1, wh=[]), stock(1, sku=""),
                 stock(1, lot="x"*49), stock(1, lot="x "), stock(1, lot="王")):
        q("/receive", body, key="one", code=400)
    for body in (order("A", discount=11), order("A", discount=-1), order("A", discount=False),
                 order("A", until=2.0), order("A", lines=[line(1)]*2),
                 order("A", lines=[line(1, price=False)]), order("A") | {"lines": []},
                 order("A", lines=[line(1) | {"foo": 9}])):
        q("/orders", body, key="one", code=400)
    for bad in ("after=-2", "after=", "limit=+2", "limit=0", "limit=101", "limit=1.0",
                "limit=2&limit=3", "before=3", "after=one"):
        q("/events?" + bad, code=400)
    for value in (-1, 0.0, False):
        q("/clock", {"now": value}, code=400)
    for body in [dict(worker="x", limit=n, ttl=t) for n, t in [(0, 1), (101, 1),
                                                              (1, True), (1, 0), (1, 1000001)]]:
        q("/claim", body, code=400)
    for bad in (0, -1, True, 1.0):
        q("/ack", dict(worker="x", seq=bad, attempt=1), code=400)
    assert empty == s.snapshot()
    red = q("/receive", stock(1), key="one")
    q("/receive", stock(1), key="one", role="clerk", code=403)
    q("/receive", stock(1.0), key="one", code=400)
    q("/receive", stock(True), key="one", code=400)
    q("/clock", {"now": 0}, key="one", code=409)
    q("/receive", stock(2), key="one", code=409)
    request = order("A", lines=[line(1), line(1, id="a")])
    q("/orders", request, code=409, key="two")
    q("/receive", stock(2))
    before = s.snapshot()
    assert red == q("/receive", dict(reversed(list(stock(1).items()))), key="one")
    assert before == s.snapshot()
    first = q("/orders", request, role="clerk", key="two")
    q("/orders", request, role="viewer", key="two", code=403)
    q("/orders", request | {"lines": request["lines"][::-1]}, key="two", code=409)
    q("/ship", items("A", ("L", 1), ("L", 1)), code=400)
    q("/ship", items("A"), code=400)
    shipped = items("A", ("L", 1))
    q("/ship", shipped, key="ship", role="clerk")
    q("/ship", items("A", ("L", True)), key="ship", code=400)
    q("/cancel", {"id": "A"}, role="clerk")
    q("/return", shipped, role="clerk")
    before = s.snapshot("A")
    assert first == q("/orders", request, key="two")
    assert first["status"] == "open" and q("/orders/A", role="viewer")["status"] == "cancelled"
    q("/orders/A", tenant="blue", code=404)
    q("/cancel", {"id": "A"}, tenant="blue", code=404)
    q("/receive", stock(5), tenant="blue", key="one")
    q("/orders", order("A", 3), tenant="blue", key="two")
    q("/clock", {"now": 6}, tenant="blue")
    assert q("/events", tenant="blue")[0]["seq"] == 1
    assert q("/summary", tenant="blue")["held"] == 3
    assert before == s.snapshot("A")

print("Authorization, strict validation, retry identity and isolation passed")
