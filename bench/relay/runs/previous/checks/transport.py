import unittest

from support import Case, items, line, lot, order


class Transport(Case):
    def test_roles_isolation_and_replays(self):
        api = self.api
        for options in [dict(role=None), dict(tenant=None), dict(role="admin"), dict(tenant="Red")]:
            api("/summary", expected=403, **options)
            api("/orders", order(), 403, **options)
        api("/missing", expected=404)
        api("/missing", {}, 404)
        received = api("/receive", lot(2), key="same")
        api("/receive", lot(2), 403, role="clerk", key="same")
        for path in ("/clock", "/move", "/claim", "/ack"):
            api(path, {}, 403, role="clerk")
        api("/receive", lot(1, expiry=1), tenant="blue", key="same")
        self.assertEqual(api("/stock", tenant="blue")[0]["on_hand"], 1)
        self.assertEqual(api("/events", tenant="blue")[0]["seq"], 1)
        body = order(lines=[line(), line(id="j")])
        placed = api("/orders", body, key="p", role="clerk")
        api("/orders", body, 403, role="viewer", key="p")
        api("/orders/o", expected=404, tenant="blue")
        api("/ship", items(i=1), 404, tenant="blue")
        api("/clock", {"now": 1}, tenant="blue")
        api("/receive", lot(3, lot="x", expiry=20), tenant="blue")
        api("/orders", order(), tenant="blue", key="p")
        self.assertEqual(api("/orders/o", tenant="blue", role="viewer")["gross"], 1)
        self.assertEqual(api("/summary")["now"], 0)
        shipped = api("/ship", items(i=1), key="s")
        api("/cancel", {"id": "o"})
        api("/return", items(i=1))
        api("/clock", {"now": 99})
        before = self.snapshot()
        self.stop()
        self.api, _ = self.start()
        api = self.api
        self.assertEqual(api("/receive", dict(reversed(list(lot(2).items()))), key="same"), received)
        self.assertEqual(api("/orders", dict(reversed(list(body.items()))), key="p"), placed)
        self.assertEqual(api("/ship", items(i=1), role="clerk", key="s"), shipped)
        api("/orders", order(lines=[line(id="j"), line()]), 409, key="p")
        api("/ship", items(i=True), 400, key="s")
        api("/ship", items(i=1.0), 400, key="s")
        api("/cancel", {"id": "o"}, 409, key="s")
        api("/receive", lot(3), 409, key="same")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(api("/summary", role="viewer", tenant="blue")["now"], 1)

    def test_bad_inputs_do_not_change_state_or_consume_keys(self):
        api = self.api
        before = self.snapshot()
        for bad in [b"", b"{", b"null", b"\xff", b'{"now":0,"now":2}', [], True, 5,
                    {}, {"Now": 1}, {"now": 0, "extra": 1}, {"now": False}, {"now": -1},
                    {"now": "1"}, {"now": 1.1}, b'{"now":NaN}']:
            api("/clock", bad, 400, key="reusable")
        for key in (False, "", "  "):
            api("/clock", {"now": 0}, 400, key=key)
        for bad in (0, -1, 1_000_001, True, "2", 1.0, None, [], {}):
            api("/receive", lot(bad), 400)
            api("/orders", order(lines=[line(price=bad)]), 400)
            api("/ship", items(i=bad), 400)
            api("/claim", dict(worker="w", limit=2, ttl=bad), 400)
        for bad in ("", "abc\n", ":", "/", "d" * 49, "汉", "a b", 1):
            api("/receive", lot(1, wh=bad), 400)
            api("/cancel", {"id": bad}, 400)
        for bad in [order(lines=[]), order(lines=[line(), line()]), order(discount=2),
                    order(discount=-1), order(discount=True), order(lines=[dict(line(), x=1)])]:
            api("/orders", bad, 400)
        for path in ("/ship", "/return"):
            api(path, items(), 400)
            api(path, dict(id="o", items=[dict(line="x", qty=1)]*2), 400)
        api("/ack", dict(worker="w", seq=0, attempt=1), 400)
        api("/claim", dict(worker="w", limit=101, ttl=1), 400)
        api("/move", dict(src="A", dst="A", sku="S", lot="L", qty=1), 400)
        for query in ("after=-1", "limit=0", "limit=101", "limit=1.0", "after=1&after=2",
                      "after=", "limit=true", "limit=+2", "after=0x10"):
            api("/events?" + query, expected=400)
        self.assertEqual(self.snapshot(), before)
        api("/clock", {"now": 7}, key="reusable")
        self.assertEqual(api("/summary")["now"], 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
