"""Order transitions, exact-cent accounting, and event delivery."""
import csv
from io import StringIO

from contract import identifier, pagination, require
from store import Store


def apportion(lines, gross, discount):
    """Largest remainder with lexical tie-break. Keep the original line order."""
    ranking = []
    remaining = discount
    for line in lines:
        weight = line["qty"] * line["price"]
        line["discount"], remainder = divmod(discount * weight, gross)
        remaining -= line["discount"]
        ranking.append((-remainder, line["id"], line))
    for _, _, line in sorted(ranking)[:remaining]:
        line["discount"] += 1


def account(order):
    paid = refunded = 0
    for line in order["lines"]:
        qty = line["qty"]
        subtotal = qty * line["price"] - line["discount"]
        shipped = line["shipped"]
        value = shipped * subtotal // qty
        paid += value
        refunded += value - (shipped - line["returned"]) * subtotal // qty
    order.update(paid=paid, refunded=refunded, net=paid-refunded)


def allocation_range(line, start, end):
    """Intersect a half-open range of unit indices with the original allocation."""
    offset = 0
    for chunk in line["alloc"]:
        stop = offset + chunk["qty"]
        overlap = min(stop, end) - max(start, offset)
        if overlap > 0:
            yield chunk["wh"], chunk["lot"], overlap
        offset = stop
        if offset >= end:
            break


def public_event(row):
    return dict(seq=row["seq"], kind=row["kind"], order=row["order_id"], tick=int(row["tick"]))


class Service(Store):
    def mutate(self, path, body):
        if path == "/orders":
            return self.place(body)
        if path in ("/ship", "/cancel", "/return"):
            return self.change(path[1:], self.order(body["id"]), body.get("items", []))
        return {"/clock": self.clock, "/receive": self.receive, "/move": self.move,
                "/claim": self.claim, "/ack": self.ack}[path](**body)

    def get(self, path, query):
        if path == "/events":
            return self.history(*pagination(query))
        if path == "/stock":
            return list(self.stock())
        if path == "/summary":
            return self.summary()
        if path == "/orders.csv":
            buf = StringIO(newline="")
            fields = ["id", "status", "paid", "refunded", "net"]
            writer = csv.DictWriter(buf, fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(self.orders())
            return buf.getvalue()
        if path.startswith("/orders/") and path.count("/") == 2 and path[8:]:
            identifier(path[8:])
            return self.order(path[8:])
        require(False, 404, "unknown route")

    def reserve(self, line, until):
        candidates = sorted(
            (r for r in self.stock(line["sku"]) if r["free"] and r["expiry"] >= until),
            key=lambda r: (r["expiry"], r["wh"], r["lot"]))
        needed = line["qty"]
        line.update(alloc=[], held=needed, shipped=0, returned=0)
        for row in candidates:
            take = min(needed, row["free"])
            self.adjust(row["wh"], line["sku"], row["lot"], 0, take)
            line["alloc"].append(dict(wh=row["wh"], lot=row["lot"], qty=take))
            needed -= take
            if not needed:
                return
        require(False, 409, "insufficient eligible stock")

    def place(self, order):
        exists = self.run("SELECT 1 FROM orders WHERE tenant=? AND id=?", order["id"]).fetchone()
        require(not exists, 409, "order id already used")
        require(order["until"] > self.now, 409, "deadline has passed")
        lines = order["lines"]
        gross = sum(line["qty"] * line["price"] for line in lines)
        order.update(status="open", gross=gross)
        apportion(lines, gross, order["discount"])
        for line in lines:
            self.reserve(line, order["until"])
        account(order)
        return self.save_order(order, "order")

    def close(self, order, status):
        for line in order["lines"]:
            for wh, lot, qty in allocation_range(line, line["shipped"], line["qty"]):
                self.adjust(wh, line["sku"], lot, 0, -qty)
            line["held"] = 0
        order["status"] = status

    def change(self, kind, order, items):
        by_id = {line["id"]: line for line in order["lines"]}
        require(all(it["line"] in by_id for it in items), 404, "unknown line")
        require((order["status"] == "open") == (kind != "return"), 409,
                "operation invalid in current order status")
        if kind == "cancel":
            self.close(order, "cancelled")
        for item in items:
            line = by_id[item["line"]]
            qty = item["qty"]
            if kind == "ship":
                require(qty <= line["held"], 409, "not enough held units")
                start = line["shipped"]
                for wh, lot, n in allocation_range(line, start, start + qty):
                    self.adjust(wh, line["sku"], lot, -n, -n)
                line["shipped"] += qty
                line["held"] -= qty
            else:
                end = line["shipped"] - line["returned"]
                require(qty <= end, 409, "too many units returned")
                for wh, lot, n in reversed(list(allocation_range(line, end - qty, end))):
                    self.add_stock(wh, line["sku"], lot, n)
                line["returned"] += qty
        if kind == "ship" and not any(line["held"] for line in by_id.values()):
            order["status"] = "fulfilled"
        account(order)
        return self.save_order(order, kind)

    def clock(self, now):
        require(now >= self.now, 409, "clock cannot go backward")
        expired = []
        if now > self.now:
            self.now = now
            self.save_clock()
            due = [o for o in self.orders() if o["status"] == "open" and o["until"] <= now]
            for order in sorted(due, key=lambda o: (o["until"], o["id"])):
                self.close(order, "expired")
                self.save_order(order, "expire")
                expired.append(order["id"])
        return dict(now=now, expired=expired)

    def summary(self):
        totals = dict(now=self.now, orders=0, open=0, held=0, shipped=0, returned=0,
                      paid=0, refunded=0, net=0)
        for order in self.orders():
            totals["orders"] += 1
            totals["open"] += int(order["status"] == "open")
            for col in ("paid", "refunded", "net"):
                totals[col] += order[col]
            for line in order["lines"]:
                for col in ("held", "shipped", "returned"):
                    totals[col] += line[col]
        return totals

    def history(self, after, limit):
        if after >= self.seq:
            return []
        return [public_event(row) for row in self.run(
            "SELECT * FROM events WHERE tenant=? AND seq>? ORDER BY seq LIMIT ?", after, limit)]

    def claim(self, worker, limit, ttl):
        # Materialize the selected rows before updating the same table.
        chosen = []
        for row in self.run("SELECT * FROM events WHERE tenant=? AND acked=0 ORDER BY seq"):
            if row["deadline"] is None or int(row["deadline"]) <= self.now:
                chosen.append(row)
                if len(chosen) == limit:
                    break
        until = self.now + ttl
        events = []
        for row in chosen:
            attempt = row["attempt"] + 1
            self.db.execute("""UPDATE events SET worker=?,attempt=?,deadline=?
                               WHERE tenant=? AND seq=?""",
                            (worker, attempt, str(until), self.tenant, row["seq"]))
            events.append(dict(public_event(row), attempt=attempt, until=until))
        return {"events": events}

    def ack(self, worker, seq, attempt):
        require(seq <= self.seq, 404, "unknown event")
        row = self.run("SELECT * FROM events WHERE tenant=? AND seq=?", seq).fetchone()
        require(not row["acked"] and row["worker"] == worker and row["attempt"] == attempt
                and int(row["deadline"]) > self.now, 409, "invalid or expired lease")
        self.run("UPDATE events SET acked=1 WHERE tenant=? AND seq=?", seq)
        return {"acknowledged": seq}
