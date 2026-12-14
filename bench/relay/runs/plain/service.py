"""Domain operations for a single tenant inside a single SQLite transaction."""

import csv
import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from contract import Problem, identifier, pagination, require


def connect(path):
    db = sqlite3.connect(path, timeout=30, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def initialize(path):
    with closing(connect(path)) as db:
        db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def conflict_unless(condition, message):
    require(condition, message, 409)


def apportion(lines, discount):
    gross = sum(line["price"] * line["qty"] for line in lines)
    ranking = []
    for line in lines:
        share, remainder = divmod(line["price"] * line["qty"] * discount, gross)
        line.update(discount=share, held=line["qty"], shipped=0, returned=0, alloc=[])
        ranking.append((-remainder, line["id"], line))
    left = discount - sum(line["discount"] for line in lines)
    for _, _, line in sorted(ranking)[:left]:
        line["discount"] += 1
    return gross


def account(order):
    paid = net = 0
    for line in order["lines"]:
        subtotal = line["qty"] * line["price"] - line["discount"]
        paid += line["shipped"] * subtotal // line["qty"]
        net += (line["shipped"] - line["returned"]) * subtotal // line["qty"]
    order.update(paid=paid, refunded=paid - net, net=net)


def portions(line, start, end):
    """Intersect [start, end) with original allocation spans, in shipment order."""
    offset = 0
    for allocation in line["alloc"]:
        stop = offset + allocation["qty"]
        units = min(stop, end) - max(offset, start)
        if units > 0:
            yield allocation, units
        if stop >= end:
            break
        offset = stop


def event(row):
    return dict(seq=row["seq"], kind=row["kind"], order=row["order_id"],
                tick=int(row["tick"]))


class Service:
    def __init__(self, db, tenant):
        self.sql = db.execute
        self.tenant = tenant
        self.now = int(self.sql("SELECT tick FROM clocks WHERE tenant=?", (tenant,)).fetchone()[0])

    def post(self, key, route, obj):
        # Validation and authorization precede this method. Capture the canonical
        # request before enriching the order object with reservations and totals.
        body = encode(obj)
        saved = self.sql("SELECT * FROM responses WHERE tenant=? AND key=?",
                         (self.tenant, key)).fetchone()
        if saved:
            conflict_unless((saved["route"], saved["body"]) == (route, body),
                            "Idempotency key already used")
            return saved["status"], saved["result"]

        handler = {
            "/clock": self.clock, "/receive": self.receive, "/move": self.move,
            "/orders": self.place, "/ship": self.ship, "/cancel": self.cancel,
            "/return": self.restore, "/claim": self.claim, "/ack": self.ack,
        }[route]
        result = encode(handler(obj))
        if route not in ("/clock", "/claim", "/ack"):
            kind = "order" if route == "/orders" else route[1:]
            self.append(kind, obj.get("id"))
        self.sql("INSERT INTO responses VALUES(?,?,?,?,?,?)",
                 (self.tenant, key, route, body, 200, result))
        return 200, result

    def get(self, route, query):
        if route == "/events":
            return self.events(*pagination(query))
        if route.startswith("/orders/") and route.count("/") == 2:
            name = route.split("/")[-1]
            identifier(name)
            require(not query)
            return self.order(name)
        handler = {"/stock": self.inventory, "/summary": self.summary,
                   "/orders.csv": self.export}.get(route)
        require(handler, "Unknown route", 404)
        require(not query, "Unexpected query string")
        return handler()

    def clock(self, obj):
        tick = obj["now"]
        conflict_unless(tick >= self.now, "Clock cannot go backwards")
        self.now = tick
        self.sql("UPDATE clocks SET tick=? WHERE tenant=?", (str(tick), self.tenant))
        # Materialize the batch before updating the same index.
        due = self.sql("""
            SELECT document FROM orders WHERE tenant=? AND open_until IS NOT NULL
            AND (length(open_until),open_until) <= (?,?)
            ORDER BY length(open_until),open_until,id
        """, (self.tenant, len(str(tick)), str(tick))).fetchall()
        expired = []
        for row in due:
            order = json.loads(row[0])
            self.close(order, "expired")
            expired.append(order["id"])
            self.append("expire", order["id"])
        return dict(now=tick, expired=expired)

    def add(self, wh, sku, lot, qty):
        self.sql("""
            INSERT INTO stock(tenant,sku,wh,lot,on_hand) VALUES(?,?,?,?,?)
            ON CONFLICT(tenant,sku,wh,lot) DO UPDATE SET on_hand=on_hand+excluded.on_hand
        """, (self.tenant, sku, wh, lot, qty))

    def receive(self, obj):
        sku, lot, expiry = obj["sku"], obj["lot"], obj["expiry"]
        conflict_unless(expiry > self.now, "Lot is expired")
        key = (self.tenant, sku, lot)
        self.sql("INSERT OR IGNORE INTO lots VALUES(?,?,?,?)", (*key, str(expiry)))
        known = self.sql("SELECT expiry FROM lots WHERE tenant=? AND sku=? AND lot=?",
                         key).fetchone()[0]
        conflict_unless(int(known) == expiry, "Inconsistent lot expiry")
        self.add(obj["wh"], sku, lot, obj["qty"])
        return obj

    def move(self, obj):
        sku, lot, qty = obj["sku"], obj["lot"], obj["qty"]
        key = (self.tenant, sku, obj["src"], lot)
        row = self.sql("""
            SELECT on_hand-held,expiry FROM stock JOIN lots USING(tenant,sku,lot)
            WHERE tenant=? AND sku=? AND wh=? AND lot=?
        """, key).fetchone()
        require(row, "Unknown source lot", 404)
        conflict_unless(row[0] >= qty and int(row[1]) > self.now, "Stock unavailable")
        self.sql("""UPDATE stock SET on_hand=on_hand-?
                    WHERE tenant=? AND sku=? AND wh=? AND lot=?""", (qty, *key))
        self.add(obj["dst"], sku, lot, qty)
        return obj

    def inventory(self):
        rows = self.sql("""
            SELECT wh,sku,lot,expiry,on_hand,held FROM stock JOIN lots USING(tenant,sku,lot)
            WHERE tenant=? AND on_hand>0 ORDER BY wh,sku,lot
        """, (self.tenant,))
        result = []
        for row in rows:
            expiry = int(row["expiry"])
            free = row["on_hand"] - row["held"] if expiry > self.now else 0
            result.append(dict(row, expiry=expiry, free=free))
        return result

    def adjust(self, line, allocation, physical, held):
        self.sql("""UPDATE stock SET on_hand=on_hand+?, held=held+?
                    WHERE tenant=? AND sku=? AND wh=? AND lot=?""",
                 (physical, held, self.tenant, line["sku"], allocation["wh"], allocation["lot"]))

    def reserve(self, line, until):
        candidates = self.sql("""
            SELECT wh,lot,on_hand-held AS available
            FROM stock JOIN lots USING(tenant,sku,lot)
            WHERE tenant=? AND sku=? AND on_hand>held AND (length(expiry),expiry)>=(?,?)
            ORDER BY length(expiry),expiry,wh,lot
        """, (self.tenant, line["sku"], len(str(until)), str(until))).fetchall()
        remaining = line["qty"]
        for row in candidates:
            units = min(remaining, row["available"])
            allocation = dict(wh=row["wh"], lot=row["lot"], qty=units)
            self.adjust(line, allocation, 0, units)
            line["alloc"].append(allocation)
            remaining -= units
            if not remaining:
                return
        raise Problem(409, "Insufficient eligible stock")

    def place(self, order):
        conflict_unless(order["until"] > self.now, "Order deadline must be in the future")
        existing = self.sql("SELECT 1 FROM orders WHERE tenant=? AND id=?",
                            (self.tenant, order["id"])).fetchone()
        conflict_unless(not existing, "Order ID already used")
        order.update(status="open", gross=apportion(order["lines"], order["discount"]))
        for line in order["lines"]:
            self.reserve(line, order["until"])
        return self.save(order)

    def save(self, order):
        account(order)
        deadline = str(order["until"]) if order["status"] == "open" else None
        self.sql("""
            INSERT INTO orders VALUES(?,?,?,?)
            ON CONFLICT(tenant,id) DO UPDATE SET
            open_until=excluded.open_until,document=excluded.document
        """, (self.tenant, order["id"], deadline, encode(order)))
        return order

    def order(self, name):
        row = self.sql("SELECT document FROM orders WHERE tenant=? AND id=?",
                       (self.tenant, name)).fetchone()
        require(row, "Unknown order", 404)
        return json.loads(row[0])

    @staticmethod
    def batch(order, items):
        lines = {line["id"]: line for line in order["lines"]}
        for item in items:
            line = lines.get(item["line"])
            require(line, "Unknown line", 404)
            yield line, item["qty"]

    def ship(self, obj):
        order = self.order(obj["id"])
        conflict_unless(order["status"] == "open", "Order is closed")
        for line, qty in self.batch(order, obj["items"]):
            conflict_unless(qty <= line["held"], "Too many units to ship")
            start = line["shipped"]
            for allocation, units in portions(line, start, start + qty):
                self.adjust(line, allocation, -units, -units)
            line["held"] -= qty
            line["shipped"] += qty
        if all(line["held"] == 0 for line in order["lines"]):
            order["status"] = "fulfilled"
        return self.save(order)

    def close(self, order, status):
        for line in order["lines"]:
            for allocation, units in portions(line, line["shipped"], line["qty"]):
                self.adjust(line, allocation, 0, -units)
            line["held"] = 0
        order["status"] = status
        return self.save(order)

    def cancel(self, obj):
        order = self.order(obj["id"])
        conflict_unless(order["status"] == "open", "Order is closed")
        return self.close(order, "cancelled")

    def restore(self, obj):
        order = self.order(obj["id"])
        conflict_unless(order["status"] != "open", "Order is still open")
        for line, qty in self.batch(order, obj["items"]):
            end = line["shipped"] - line["returned"]
            conflict_unless(qty <= end, "Too many units to return")
            for allocation, units in reversed(list(portions(line, end - qty, end))):
                self.adjust(line, allocation, units, 0)
            line["returned"] += qty
        return self.save(order)

    def orders(self):
        for row in self.sql("SELECT document FROM orders WHERE tenant=? ORDER BY id",
                            (self.tenant,)):
            yield json.loads(row[0])

    def summary(self):
        totals = dict(now=self.now, orders=0, open=0, held=0, shipped=0, returned=0,
                      paid=0, refunded=0, net=0)
        for order in self.orders():
            totals["orders"] += 1
            totals["open"] += order["status"] == "open"
            for field in ("paid", "refunded", "net"):
                totals[field] += order[field]
            for line in order["lines"]:
                for field in ("held", "shipped", "returned"):
                    totals[field] += line[field]
        return totals

    def export(self):
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, ["id", "status", "paid", "refunded", "net"],
                                extrasaction="ignore")
        writer.writeheader()
        writer.writerows(self.orders())
        return stream.getvalue()


    def append(self, kind, name):
        # BEGIN IMMEDIATE serializes writers across processes, including the
        # sequence lookup. A rollback leaves no hole.
        seq = self.sql("SELECT coalesce(max(seq),0)+1 FROM events WHERE tenant=?",
                       (self.tenant,)).fetchone()[0]
        self.sql("INSERT INTO events(tenant,seq,kind,order_id,tick) VALUES(?,?,?,?,?)",
                 (self.tenant, seq, kind, name, str(self.now)))

    def events(self, after, limit):
        if after >= (1 << 63) - 1:
            return []
        rows = self.sql("""SELECT * FROM events WHERE tenant=? AND seq>?
                           ORDER BY seq LIMIT ?""", (self.tenant, after, limit))
        return [event(row) for row in rows]

    def claim(self, obj):
        now = str(self.now)
        rows = self.sql("""
            SELECT * FROM events WHERE tenant=? AND acked=0 AND
            (lease_end IS NULL OR (length(lease_end),lease_end)<=(?,?))
            ORDER BY seq LIMIT ?
        """, (self.tenant, len(now), now, obj["limit"])).fetchall()
        until = self.now + obj["ttl"]
        claimed = []
        for row in rows:
            attempt = row["attempt"] + 1
            self.sql("""UPDATE events SET worker=?, attempt=?, lease_end=?
                        WHERE tenant=? AND seq=?""",
                     (obj["worker"], attempt, str(until), self.tenant, row["seq"]))
            claimed.append(dict(event(row), attempt=attempt, until=until))
        return {"events": claimed}

    def ack(self, obj):
        key = self.tenant, obj["seq"]
        require(obj["seq"] < 1 << 63, "Unknown sequence", 404)
        row = self.sql("SELECT * FROM events WHERE tenant=? AND seq=?", key).fetchone()
        require(row, "Unknown sequence", 404)
        conflict_unless(not row["acked"] and row["worker"] == obj["worker"] and
                        row["attempt"] == obj["attempt"] and int(row["lease_end"]) > self.now,
                        "No matching active delivery")
        self.sql("UPDATE events SET acked=1 WHERE tenant=? AND seq=?", key)
        return {"seq": obj["seq"], "acked": True}
