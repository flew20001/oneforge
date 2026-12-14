"""Compare HTTP state with an independent simulation of individual physical units."""
from collections import Counter
from fractions import Fraction
from random import Random

from support import items, line, order, server, stock


def check_history(q, seed):
    random = Random(seed)
    # Each element is an actual unit, with its allocation priority as sort key.
    units = []
    for wh in ("B", "A"):
        for lot, expiry in (("x", 20), ("y", 35), ("z", 20)):
            units.extend([(expiry, wh, lot)] * 6)
            q("/receive", stock(6, wh, lot, expiry))
    count = paid = refunded = shipped = returned = 0
    for step in range(8):
        oid = f"s{seed}-{step}"
        lines = [line(random.randint(1, 4), key, random.randint(1, 9)) for key in "zBa"]
        discount = random.randint(0, sum(l["price"] * l["qty"] for l in lines))
        order_value = sum(l["price"] * l["qty"] for l in lines)
        weights = {l["id"]: Fraction(discount * l["price"] * l["qty"], order_value)
                   for l in lines}
        shares = {name: int(value) for name, value in weights.items()}
        ranked = sorted(weights, key=lambda k: (-(weights[k] % 1), k))
        for name in ranked[:discount - sum(shares.values())]:
            shares[name] += 1
        allocated = q("/orders", order(oid, discount=discount, lines=lines))
        count += 1
        picked = {}
        cents = {}
        available = sorted(units)
        for l, actual in zip(lines, allocated["lines"], strict=True):
            name, qty = l["id"], l["qty"]
            assert actual["id"] == name and actual["discount"] == shares[name]
            expected = available[:qty]
            del available[:qty]
            got = [(part["wh"], part["lot"]) for part in actual["alloc"]
                   for _ in range(part["qty"])]
            assert got == [unit[1:] for unit in expected]
            # Assign individual cents as each successive unit crosses its threshold.
            credit = Fraction(l["price"] * qty - shares[name], qty)
            carry = 0
            cents[name] = []
            for _ in range(qty):
                carry += credit
                cents[name].append(int(carry))
                carry %= 1
            picked[name] = expected
        batch = []
        for l in lines:
            name, qty = l["id"], l["qty"]
            take = qty if step % 2 == 0 else random.randint(0, qty)
            if take:
                batch.append((name, take))
            paid += sum(cents[name][:take])
            shipped += take
            picked[name] = picked[name][:take]
            cents[name] = cents[name][:take]
            for unit in picked[name]:
                units.remove(unit)
        if batch:
            q("/ship", items(oid, *batch))
        if sum(qty for _, qty in batch) < sum(l["qty"] for l in lines):
            q("/cancel", dict(id=oid))
        # Return some units first. Each return pops the most recent individual unit.
        for final in (False, True):
            batch = []
            for name, stack in picked.items():
                n = len(stack) if final else random.randint(0, len(stack))
                if n:
                    batch.append((name, n))
                for _ in range(n):
                    units.append(stack.pop())
                    refunded += cents[name].pop()
                    returned += 1
            if batch:
                q("/return", items(oid, *batch))
            observed = q("/summary")
            assert observed == dict(now=0, orders=count, open=0, held=0, shipped=shipped,
                                    returned=returned, paid=paid, refunded=refunded,
                                    net=paid - refunded), (seed, step, observed)
            balances = {(r["expiry"], r["wh"], r["lot"]): r["free"] for r in q("/stock")}
            assert balances == Counter(units), (seed, step, balances)
        assert paid == refunded and len(units) == 36


for seed in (7, 19, 50):
    with server() as s:
        check_history(s.call, seed)

with server() as s:
    for _ in range(101):
        s.call("/receive", stock(1))
    first = s.call("/events")
    assert [event["seq"] for event in first] == list(range(1, 101))
    page = s.call("/events?after=100")
    assert [event["seq"] for event in page] == [101]
    claim = dict(worker="W", limit=100, ttl=1)
    assert [event["seq"] for event in s.call("/claim", claim)["events"]] == list(range(1, 101))
    assert [event["seq"] for event in s.call("/claim", claim)["events"]] == [101]

print("Three seeded histories, 24 orders, 48 intermediate comparisons and 101-event paging passed")
