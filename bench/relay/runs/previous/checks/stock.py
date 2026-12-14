import csv
import io
import unittest

from support import Case, items, line, lot, order


class Stock(Case):
    def test_split_shipment_and_reverse_returns(self):
        api = self.api
        for batch in [lot(9, expiry=9), lot(2, "B", "X"), lot(2, "A", "Z"),
                      lot(2, "A", "B"), lot(1, "A", "A", 11)]:
            api("/receive", batch)
        before = self.snapshot()
        api("/orders", order(lines=[line(4), line(4, id="j")]), 409, key="retry")
        self.assertEqual(self.snapshot(), before)
        api("/orders/o", expected=404)
        # Gross 35 and 14, discount 4 distributed 3 and 1.
        placed = api("/orders", order(discount=4, lines=[line(5, 7), line(2, 7, "j")]),
                     key="retry", role="clerk")
        first, second = placed["lines"]
        self.assertEqual((placed["gross"], first["discount"], second["discount"]), (49, 3, 1))
        self.assertEqual(first["alloc"], [dict(wh="A", lot="B", qty=2),
                                         dict(wh="A", lot="Z", qty=2),
                                         dict(wh="B", lot="X", qty=1)])
        self.assertEqual(second["alloc"], [dict(wh="B", lot="X", qty=1),
                                          dict(wh="A", lot="A", qty=1)])
        self.assertEqual(api("/orders/o"), placed)
        before = self.snapshot()
        api("/move", dict(src="A", dst="D", sku="S", lot="B", qty=1), 409)
        api("/ship", items(i=3, j=3), 409)
        api("/ship", items(i=1, unknown=1), 404)
        api("/return", items(i=1), 409)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(api("/orders/o"), placed)
        self.assertEqual(api("/ship", items(i=3), role="clerk")["paid"], 19)
        shipped = api("/ship", items(i=2, j=1))
        self.assertEqual((shipped["status"], shipped["paid"]), ("open", 38))
        cancelled = api("/cancel", {"id": "o"}, role="clerk")
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["lines"][1]["held"], 0)
        api("/cancel", {"id": "o"}, 409)
        api("/orders", order(), 409)
        api("/ship", items(j=1), 409)
        api("/clock", {"now": 10})
        before = self.snapshot()
        api("/return", items(i=2, j=2), 409)
        api("/return", items(x=1), 404)
        self.assertEqual(self.snapshot(), before)
        returned = api("/return", items(i=2), role="clerk")
        self.assertEqual(returned["refunded"], 13)
        self.assertEqual(returned["lines"][0]["alloc"], first["alloc"])
        self.assertEqual([(r["lot"], r["on_hand"], r["free"]) for r in api("/stock")],
                         [("A", 1, 1), ("L", 9, 0), ("Z", 1, 0), ("X", 1, 0)])
        again = api("/return", items(i=2, j=1))
        self.assertEqual(again, api("/orders/o"))
        self.assertEqual(again["status"], "cancelled")
        self.assertEqual(api("/summary"), dict(now=10, orders=1, open=0, held=0,
                                               shipped=6, returned=5, paid=38, refunded=32, net=6))
        api("/return", items(i=2), 409)
        self.assertEqual([e["kind"] for e in api("/events")],
                         ["receive"]*5 + ["order", "ship", "ship", "cancel", "return", "return"])

    def test_mixed_skus_independent_lots_and_partial_moves(self):
        api = self.api
        api("/receive", lot(5, sku="x"))
        api("/receive", lot(2, sku="X", expiry=20))
        p = api("/orders", order(lines=[line(2, 90, sku="x"), line(1, 20, "j", "X")]))
        self.assertEqual(p["gross"], 200)
        move = dict(src="A", dst="B", sku="x", lot="L", qty=3)
        api("/move", dict(move, qty=4), 409)
        api("/move", move)
        self.assertEqual([(r["wh"], r["sku"], r["expiry"], r["held"], r["free"])
                          for r in api("/stock")],
                         [("A", "X", 20, 1, 1), ("A", "x", 10, 2, 0), ("B", "x", 10, 0, 3)])
        api("/orders", order("other", lines=[line(3, sku="x")]))
        api("/ship", items(i=1, j=1))
        api("/cancel", {"id": "o"})
        api("/return", items(j=1, i=1))
        self.assertEqual(api("/summary"), dict(now=0, orders=2, open=1, held=3, shipped=2,
                                               returned=2, paid=110, refunded=110, net=0))
        self.assertEqual([r["free"] for r in api("/stock")], [2, 2, 0])

    def test_ties_fulfillment_and_export(self):
        api = self.api
        api("/receive", lot(7))
        p = api("/orders", order("z", discount=2, lines=[line(1, 5, k) for k in "zAa"]))
        self.assertEqual([(l["id"], l["discount"]) for l in p["lines"]],
                         [("z", 0), ("A", 1), ("a", 1)])
        api("/orders", order("B", discount=1))
        api("/ship", items("B", i=1))
        self.assertEqual(api("/ship", items("z", A=1, a=1, z=1))["status"], "fulfilled")
        self.assertEqual(api("/return", items("z", A=1))["status"], "fulfilled")
        self.assertEqual(list(csv.reader(io.StringIO(api("/orders.csv", role="viewer")))),
                         [["id", "status", "paid", "refunded", "net"],
                          ["B", "fulfilled", "0", "0", "0"], ["z", "fulfilled", "13", "4", "9"]])

    def test_moves_expiry_and_exact_large_prices(self):
        api = self.api
        api("/receive", lot(1_000_000))
        move = dict(src="A", dst="B", sku="S", lot="L", qty=1_000_000)
        api("/move", dict(move, src="Z"), 404)
        api("/move", move)
        self.assertEqual(api("/stock"), [dict(wh="B", sku="S", lot="L", expiry=10,
                                               on_hand=1_000_000, held=0, free=1_000_000)])
        api("/receive", lot(1, "C", expiry=11), 409)
        api("/receive", lot(1_000_000, "C"))
        p = api("/orders", order(lines=[line(1_000_000, 1_000_000),
                                        line(999_999, 1_000_000, "j")], discount=1_999_998_999_999))
        self.assertEqual([l["discount"] for l in p["lines"]], [999_999_999_999, 999_999_000_000])
        self.assertEqual(api("/ship", items(i=999_999))["paid"], 0)
        self.assertEqual(api("/ship", items(i=1))["paid"], 1)
        api("/clock", {"now": 10})
        api("/move", dict(move, src="C", qty=1), 409)
        api("/receive", lot(1), 409)
        self.assertEqual(api("/events")[1], dict(seq=2, kind="move", order=None, tick=0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
