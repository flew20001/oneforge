import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

from support import Case, items, lot, order


class Races(Case):
    def setUp(self):
        super().setUp()
        other, _ = self.start()
        self.clients = self.api, other

    def compete(self, n, action):
        ready = threading.Barrier(n, timeout=10)

        def attempt(i):
            ready.wait()
            return action(self.clients[i % 2], i)

        with ThreadPoolExecutor(max_workers=n) as pool:
            return list(pool.map(attempt, range(n)))

    def test_one_commit_no_oversell(self):
        replies = self.compete(12, lambda api, _: api.request("/receive", lot(1), key="inbound"))
        self.assertEqual([replies[0]] * 12, replies)
        self.assertEqual(replies[0][0], 200)
        self.assertEqual(self.api("/stock")[0]["on_hand"], 1)
        orders = self.compete(10, lambda api, i: api.request("/orders", order(str(i))))
        self.assertEqual(sorted(status for status, _ in orders), [200] + [409]*9)
        winner = next(body["id"] for status, body in orders if status == 200)
        self.assertEqual(self.api("/summary")["held"], 1)
        shipped = self.compete(8, lambda api, _: api("/ship", items(winner, i=1), key="post"))
        self.assertEqual(shipped, [shipped[0]]*8)
        self.assertEqual(shipped[0]["status"], "fulfilled")
        self.assertEqual(self.api("/stock"), [])
        self.assertEqual([(e["seq"], e["kind"]) for e in self.api("/events")],
                         [(1, "receive"), (2, "order"), (3, "ship")])

    def test_exclusive_leases_and_gapless_history(self):
        self.compete(16, lambda api, i: api("/receive", lot(1, lot=str(i))))
        claim = dict(limit=3, ttl=2)
        batches = self.compete(8, lambda api, i: api("/claim", dict(claim, worker=str(i)))["events"])
        events = [e for batch in batches for e in batch]
        self.assertEqual(sorted(e["seq"] for e in events), list(range(1, 17)))
        self.assertTrue(all((e["attempt"], e["until"]) == (1, 2) for e in events))
        self.assertEqual(sorted(map(len, batches)), [0, 0, 1, 3, 3, 3, 3, 3])
        self.api("/clock", {"now": 2})
        leases = self.compete(8, lambda api, i: api("/claim", dict(claim, worker="W"), key="once"))
        self.assertEqual(leases, [leases[0]]*8)
        self.assertEqual([(e["seq"], e["attempt"]) for e in leases[0]["events"]],
                         [(1, 2), (2, 2), (3, 2)])
        self.assertEqual(self.api("/claim", dict(worker="W", limit=1, ttl=1))["events"][0]["seq"], 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
