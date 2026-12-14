import csv
from support import items, line, order, server, stock


def balances(rows):
    return [(r["wh"] + r["lot"], r["on_hand"], r["held"], r["free"]) for r in rows]


def allocations(order):
    return [[(a["wh"] + a["lot"], a["qty"]) for a in r["alloc"]] for r in order["lines"]]


with server() as s:
    q = s.call
    for row in [stock(2, "A", "z"), stock(2, "B", "a"), stock(2, "A", "a"),
                stock(3, "A", "e", 8), stock(3, "A", "f", 12)]:
        q("/receive", row)
    move = dict(src="A", dst="C", sku="s", lot="f", qty=2)
    q("/move", move)
    assert q("/stock")[-1]["expiry"] == 12
    before = s.snapshot()
    q("/receive", stock(1, "D", "f", 17), code=409)
    q("/move", move | {"dst": "A"}, code=400)
    q("/move", move | {"src": "D"}, code=404)
    q("/move", move, code=409)
    q("/orders", order("p", until=0), code=409)
    q("/orders", order("p", lines=[line(5), line(5, "A")]), key="reserve", code=409)
    assert s.snapshot() == before

    request = order("p", discount=3, lines=[line(5, "Z", 6), line(3, "A", 10)])
    placed = q("/orders", request, key="reserve")
    assert placed == q("/orders/p")
    assert placed["gross"] == 60 and placed["paid"] == 0
    assert [(r["id"], r["held"], r["discount"]) for r in placed["lines"]] == [
        ("Z", 5, 1), ("A", 3, 2)]
    assert allocations(placed) == [[("Aa", 2), ("Az", 2), ("Ba", 1)],
                                   [("Ba", 1), ("Af", 1), ("Cf", 1)]]
    assert balances(q("/stock")) == [
        ("Aa", 2, 2, 0), ("Ae", 3, 0, 3), ("Af", 1, 1, 0),
        ("Az", 2, 2, 0), ("Ba", 2, 2, 0), ("Cf", 2, 1, 1)]
    before = s.snapshot("p")
    q("/move", move | {"qty": 1}, code=409)
    q("/ship", items("p", ("A", 1), ("Z", 6)), code=409, key="send")
    q("/ship", items("p", ("A", 1), ("missing", 1)), code=404)
    q("/return", items("p", ("Z", 1)), code=409)
    assert before == s.snapshot("p")

    partial = q("/ship", items("p", ("Z", 1)), key="send")
    assert partial["paid"] == 5
    part2 = q("/ship", items("p", ("Z", 2), ("A", 2)))
    assert part2 == q("/orders/p") and part2["paid"] == 35 and part2["status"] == "open"
    assert balances(q("/stock")) == [
        ("Ae", 3, 0, 3), ("Az", 1, 1, 0), ("Ba", 1, 1, 0), ("Cf", 2, 1, 1)]
    cancelled = q("/cancel", dict(id="p"))
    assert cancelled == q("/orders/p") and cancelled["status"] == "cancelled"
    before = s.snapshot("p")
    q("/cancel", dict(id="p"), code=409)
    q("/orders", request, code=409)
    q("/ship", items("p", ("Z", 1)), code=409)
    q("/return", items("p", ("A", 2), ("Z", 4)), code=409)
    q("/return", items("p", ("Z", 1), ("X", 1)), code=404)
    assert before == s.snapshot("p")
    one = q("/return", items("p", ("Z", 1)))
    assert one["refunded"] == 6
    assert balances(q("/stock"))[1] == ("Az", 2, 0, 2)
    two = q("/return", items("p", ("Z", 1), ("A", 1)))
    assert two == q("/orders/p") and allocations(two) == allocations(placed)
    assert two["status"] == "cancelled"
    assert balances(q("/stock")) == [
        ("Aa", 1, 0, 1), ("Ae", 3, 0, 3), ("Af", 1, 0, 1),
        ("Az", 2, 0, 2), ("Ba", 1, 0, 1), ("Cf", 2, 0, 2)]
    assert q("/summary") == dict(now=0, orders=1, open=0, held=0, shipped=5,
                                  returned=3, paid=35, refunded=21, net=14)
    q("/return", items("p", ("Z", 2)), code=409)
    q("/orders", order("P", discount=10))
    done = q("/ship", items("P", ("L", 1)))
    assert done["status"] == "fulfilled" and done["net"] == 0
    assert q("/return", items("P", ("L", 1)))["status"] == "fulfilled"
    assert list(csv.reader(q("/orders.csv", role="viewer").splitlines())) == [
        ["id", "status", "paid", "refunded", "net"], ["P", "fulfilled", "0", "0", "0"],
        ["p", "cancelled", "35", "21", "14"]]
    assert [e["kind"] for e in q("/events")] == ["receive"] * 5 + [
        "move", "order", "ship", "ship", "cancel", "return", "return", "order", "ship", "return"]


with server() as s:
    # 24-digit intermediate proportional product. Residual cent goes to B.
    q = s.call
    q("/receive", stock(1_000_000))
    q("/receive", stock(999_999))
    placed = q("/orders", order("wide", discount=1_000_000_000_000, lines=[
        line(1_000_000, "A", 1_000_000), line(999_999, "B", 1_000_000)]))
    assert [r["discount"] for r in placed["lines"]] == [500000250000, 499999750000]
    done = q("/ship", items("wide", ("A", 1_000_000), ("B", 999_999)))
    assert done["paid"] == 999_999_000_000
    assert q("/return", items("wide", ("A", 1_000_000), ("B", 999_999)))["net"] == 0

print("FEFO, atomic batches, cumulative cents, reverse returns, exports passed")
