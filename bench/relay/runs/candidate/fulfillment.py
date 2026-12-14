"""Tenant-local physical inventory and orders. Mutate a private transaction copy."""
import csv
import io

from validation import require


def conflict_unless(condition, reason):
    require(condition, 409, reason)


def price_order(order):
    paid = refunded = 0
    for line in order["lines"]:
        qty = line["qty"]
        subtotal = qty * line["price"] - line["discount"]
        shipped = line["shipped"]
        value = shipped * subtotal // qty
        paid += value
        refunded += value - (shipped - line["returned"]) * subtotal // qty
    order.update(paid=paid, refunded=refunded, net=paid - refunded)


def apportion(order):
    lines = order["lines"]
    gross = order["gross"] = sum(row["qty"] * row["price"] for row in lines)
    remaining = order["discount"]
    ranking = []
    for row in lines:
        numerator = order["discount"] * row["qty"] * row["price"]
        row["discount"], remainder = divmod(numerator, gross)
        remaining -= row["discount"]
        ranking.append((-remainder, row["id"], row))
    for _, _, row in sorted(ranking)[:remaining]:
        row["discount"] += 1


class Inventory:
    def __init__(self, state):
        self.now = state["now"]
        self.orders = state["orders"]
        self.stock = {(s["wh"], s["sku"], s["lot"]): s for s in state["stock"]}
        self.expiries = {(s["sku"], s["lot"]): s["expiry"] for s in self.stock.values()}

    def snapshot(self):
        return dict(now=self.now, orders=self.orders, stock=list(self.stock.values()))

    def stock_view(self):
        return [dict(s, free=s["on_hand"] - s["held"] if self.now < s["expiry"] else 0)
                for _, s in sorted(self.stock.items()) if s["on_hand"]]

    def summary(self):
        result = dict(now=self.now, orders=len(self.orders), open=0,
                      held=0, shipped=0, returned=0, paid=0, refunded=0, net=0)
        for order in self.orders.values():
            result["open"] += int(order["status"] == "open")
            for key in ("paid", "refunded", "net"):
                result[key] += order[key]
            for row in order["lines"]:
                for key in ("held", "shipped", "returned"):
                    result[key] += row[key]
        return result

    def export(self):
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, "id status paid refunded net".split(), extrasaction="ignore")
        writer.writeheader()
        for key in sorted(self.orders):
            writer.writerow(self.orders[key])
        return stream.getvalue()

    def get(self, id):
        require(id in self.orders, 404, "unknown order")
        return self.orders[id]

    def receive(self, wh, sku, lot, qty, expiry):
        conflict_unless(expiry > self.now, "expired stock")
        conflict_unless(self.expiries.setdefault((sku, lot), expiry) == expiry,
                        "lot expiry mismatch")
        row = self.stock.setdefault((wh, sku, lot), dict(
            wh=wh, sku=sku, lot=lot, on_hand=0, held=0, expiry=expiry))
        row["on_hand"] += qty
        return {"on_hand": row["on_hand"]}

    def move(self, src, dst, sku, lot, qty):
        row = self.stock.get((src, sku, lot))
        require(row is not None, 404, "unknown source lot")
        conflict_unless(row["on_hand"] - row["held"] >= qty, "insufficient free units")
        result = self.receive(dst, sku, lot, qty, row["expiry"])
        row["on_hand"] -= qty
        return result

    def place(self, id, until, discount, lines):
        conflict_unless(id not in self.orders, "order ID already used")
        conflict_unless(until > self.now, "deadline reached")
        order = dict(id=id, until=until, discount=discount, lines=lines, status="open")
        apportion(order)
        eligible = sorted((s for s in self.stock.values() if s["expiry"] >= until),
                          key=lambda s: (s["expiry"], s["wh"], s["lot"]))
        by_sku = {}
        for s in eligible:
            by_sku.setdefault(s["sku"], []).append(s)
        for line in lines:
            left = line["qty"]
            line.update(held=left, shipped=0, returned=0, alloc=[])
            for s in by_sku.get(line["sku"], ()):
                taken = min(left, s["on_hand"] - s["held"])
                if taken:
                    line["alloc"].append(dict(wh=s["wh"], lot=s["lot"], qty=taken))
                    s["held"] += taken
                    left -= taken
                if not left:
                    break
            conflict_unless(left == 0, "insufficient eligible stock")
        price_order(order)
        self.orders[id] = order
        return order

    def adjust(self, line, start, stop, physical, reserved):
        """Intersect the changed unit range [start, stop) with immutable allocations.

        Each unit has a fixed ordinal. Shipment advances from the front, returns
        restore the tail of the shipped prefix, and closure frees the unshipped tail.
        """
        offset = 0
        for part in line["alloc"]:
            end = offset + part["qty"]
            changed = min(end, stop) - max(start, offset)
            if changed > 0:
                s = self.stock[part["wh"], line["sku"], part["lot"]]
                s["on_hand"] += physical * changed
                s["held"] += reserved * changed
            offset = end
        line["held"] += reserved * (stop - start)

    def process(self, id, items, *, shipping):
        order = self.get(id)
        conflict_unless((order["status"] == "open") == shipping, "wrong order status")
        lines = {row["id"]: row for row in order["lines"]}
        for item in items:
            line = lines.get(item["line"])
            require(line is not None, 404, "unknown line")
            n = item["qty"]
            if shipping:
                conflict_unless(n <= line["held"], "shipment exceeds hold")
                start = line["shipped"]
                self.adjust(line, start, start + n, -1, -1)
                line["shipped"] += n
            else:
                stop = line["shipped"] - line["returned"]
                conflict_unless(n <= stop, "return exceeds outstanding shipment")
                self.adjust(line, stop - n, stop, 1, 0)
                line["returned"] += n
        if shipping and not any(row["held"] for row in lines.values()):
            order["status"] = "fulfilled"
        price_order(order)
        return order

    def close(self, id, status="cancelled"):
        order = self.get(id)
        conflict_unless(order["status"] == "open", "order already closed")
        for row in order["lines"]:
            self.adjust(row, row["shipped"], row["qty"], 0, -1)
        order["status"] = status
        return order

    def clock(self, now):
        conflict_unless(now >= self.now, "clock cannot move backwards")
        self.now = now
        deadlines = sorted((o["until"], o["id"]) for o in self.orders.values()
                           if o["status"] == "open" and o["until"] <= now)
        for _, key in deadlines:
            self.close(key, "expired")
        return dict(now=now, expired=[key for _, key in deadlines])
