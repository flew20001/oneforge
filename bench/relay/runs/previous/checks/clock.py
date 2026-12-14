import unittest

from support import Case, items, line, lot, order


class Clock(Case):
    def test_deadline_processing_history_and_replay(self):
        api = self.api
        api("/receive", lot(10, expiry=11))
        for oid, deadline in [("z", 4), ("a", 5), ("A", 4), ("later", 11)]:
            api("/orders", order(oid, deadline, lines=[line(2, 11)]))
        api("/ship", items("z", i=1))
        api("/clock", {"now": 3})
        self.assertEqual(api("/summary")["held"], 7)
        clock = api("/clock", {"now": 5}, key="advance")
        self.assertEqual(clock, {"now": 5, "expired": ["A", "z", "a"]})
        self.assertEqual(api("/clock", {"now": 5}), {"now": 5, "expired": []})
        api("/ship", items("a", i=1), 409)
        api("/orders", order("new", 5), 409)
        api("/clock", {"now": 4}, 409)
        self.assertEqual(api("/stock")[0]["free"], 7)
        self.assertEqual(api("/events?after=6&limit=2"),
                         [dict(seq=7, kind="expire", order="A", tick=5),
                          dict(seq=8, kind="expire", order="z", tick=5)])
        self.assertEqual(api("/events?after=8"), [dict(seq=9, kind="expire", order="a", tick=5)])
        self.assertEqual(api("/orders/z")["status"], "expired")
        self.assertEqual(api("/return", items("z", i=1))["net"], 0)
        self.assertEqual(api("/clock", {"now": 11})["expired"], ["later"])
        before = self.snapshot()
        self.assertEqual(api("/clock", {"now": 5}, key="advance"), clock)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(api("/summary"), dict(now=11, orders=4, open=0, held=0, shipped=1,
                                               returned=1, paid=11, refunded=11, net=0))
        self.assertEqual(api("/stock")[0]["free"], 0)

    def test_delivery_fencing_and_restart(self):
        api = self.api
        claim = dict(worker="W", ttl=2, limit=1)
        ack = dict(worker="W", seq=1, attempt=1)
        self.assertEqual(api("/claim", claim, key="empty"), {"events": []})
        api("/ack", ack, 404)
        api("/receive", lot(1))
        api("/orders", order())
        api("/ack", ack, 409)
        self.assertEqual(api("/claim", claim, key="empty"), {"events": []})
        first = api("/claim", claim, key="first")
        self.assertEqual(first["events"], [dict(seq=1, kind="receive", order=None, tick=0,
                                                attempt=1, until=2)])
        self.assertEqual(api("/claim", claim)["events"][0]["seq"], 2)
        api("/ack", dict(ack, worker="X"), 409)
        acked = api("/ack", dict(ack, seq=2), key="ack")
        api("/ack", dict(ack, seq=2), 409)
        self.stop()
        api, _ = self.start()
        self.assertEqual(api("/claim", claim)["events"], [])
        api("/clock", {"now": 2})
        api("/ack", ack, 409)
        lease = api("/claim", claim)["events"][0]
        self.assertEqual((lease["seq"], lease["attempt"], lease["until"]), (1, 2, 4))
        api("/ack", ack, 409)
        self.assertEqual(api("/claim", claim, key="first"), first)
        api("/ack", dict(ack, attempt=2))
        self.assertEqual(api("/ack", dict(ack, seq=2), key="ack"), acked)
        self.assertEqual(api("/claim", claim)["events"], [])
        self.assertEqual(api("/events"), [dict(seq=1, kind="receive", order=None, tick=0),
                                          dict(seq=2, kind="order", order="o", tick=0)])

    def test_default_history_page_and_claim_cap(self):
        api = self.api
        for _ in range(101):
            api("/receive", lot(1))
        self.assertEqual([e["seq"] for e in api("/events")], list(range(1, 101)))
        self.assertEqual(api("/events?after=100"), [dict(seq=101, kind="receive", order=None, tick=0)])
        claim = dict(worker="w", limit=100, ttl=1)
        self.assertEqual(len(api("/claim", claim)["events"]), 100)
        self.assertEqual([e["seq"] for e in api("/claim", claim)["events"]], [101])
        self.assertEqual(api("/claim", claim)["events"], [])

    def test_ticks_beyond_signed_sqlite_integers(self):
        api = self.api
        t = 10**26
        api("/clock", {"now": t})
        api("/receive", lot(1, expiry=t+1))
        api("/orders", order(until=t+1))
        self.assertEqual(api("/claim", dict(worker="w", ttl=3, limit=1))["events"][0]["until"], t+3)
        self.assertEqual(api("/clock", {"now": t+1})["expired"], ["o"])
        self.assertEqual(api("/events?after=2")[0]["tick"], t+1)
        self.assertEqual(api("/events?after=99999999999999999999"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
