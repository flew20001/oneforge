"""All writes, including original HTTP receipts, commit under one SQLite writer lock."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from fulfillment import Inventory, conflict_unless
from validation import require

APPLICATION_ID = 0x524C5931
SCHEMA = {
    "tenants": "CREATE TABLE tenants (tenant TEXT PRIMARY KEY, state TEXT NOT NULL)",
    "events": """CREATE TABLE events (
        tenant TEXT, seq INTEGER, body TEXT NOT NULL,
        attempt INTEGER NOT NULL DEFAULT 0, worker TEXT,
        deadline TEXT NOT NULL DEFAULT '0', acked INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (tenant,seq))""",
    "receipts": """CREATE TABLE receipts (
        tenant TEXT, token TEXT, route TEXT, request TEXT, status INTEGER, response TEXT,
        PRIMARY KEY (tenant,token))""",
}


def signature(db):
    objects = dict(db.execute("SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL"))
    marker = db.execute("PRAGMA application_id").fetchone()[0]
    version = db.execute("PRAGMA user_version").fetchone()[0]
    return marker, version, objects


def setup(filename):
    # Only initialize a new/zero-length file. Check again under lock for racing starts.
    path = Path(filename)
    blank = not path.exists() or path.stat().st_size == 0
    with closing(sqlite3.connect(filename, timeout=30)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        marker, version, objects = signature(db)
        if blank and not objects and not marker and not version:
            for ddl in SCHEMA.values():
                db.execute(ddl)
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            db.execute("PRAGMA user_version=1")
            empty = json.dumps(dict(now=0, orders={}, stock=[]))
            db.executemany("INSERT INTO tenants VALUES (?,?)", [(t, empty) for t in ("red", "blue")])
        elif (marker, version, objects) != (APPLICATION_ID, 1, SCHEMA):
            raise ValueError("unrecognized database format or version")


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


class Transaction:
    def __init__(self, db, tenant):
        self.db, self.tenant = db, tenant

    def query(self, sql, *bind):
        return self.db.execute(sql, (self.tenant, *bind))

    def inventory(self):
        raw, = self.query("SELECT state FROM tenants WHERE tenant=?").fetchone()
        return Inventory(json.loads(raw))

    def read(self, path, params):
        if path == "/events":
            rows = self.query("SELECT body FROM events WHERE tenant=? AND seq>? ORDER BY seq LIMIT ?",
                              min(params["after"], 2**63 - 1), params["limit"])
            return [json.loads(row[0]) for row in rows]
        inventory = self.inventory()
        if path.startswith("/orders/"):
            return inventory.get(params["id"])
        return {"/stock": inventory.stock_view, "/summary": inventory.summary,
                "/orders.csv": inventory.export}[path]()

    def append(self, kind, order, tick):
        number, = self.query(
            "SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE tenant=?").fetchone()
        body = encode(dict(seq=number, kind=kind, order=order, tick=tick))
        self.query("INSERT INTO events (tenant,seq,body) VALUES (?,?,?)", number, body)

    def claim(self, now, worker, limit, ttl):
        events = []
        rows = self.query("""SELECT seq,body,attempt,deadline FROM events
                             WHERE tenant=? AND acked=0 ORDER BY seq""")
        until = now + ttl
        for seq, body, attempt, deadline in rows:
            if int(deadline) <= now:
                events.append(dict(json.loads(body), attempt=attempt + 1, until=until))
                if len(events) == limit:
                    break
        for event in events:
            self.query("""UPDATE events SET worker=?2,attempt=?3,deadline=?4
                          WHERE tenant=?1 AND seq=?5""",
                       worker, event["attempt"], str(until), event["seq"])
        return {"events": events}

    def ack(self, now, worker, seq, attempt):
        require(seq < 2**63, 404, "unknown event")
        row = self.query("""SELECT worker,attempt,deadline,acked FROM events
                            WHERE tenant=? AND seq=?""", seq).fetchone()
        require(row is not None, 404, "unknown event")
        who, lease, deadline, acked = row
        conflict_unless(who == worker and lease == attempt and now < int(deadline)
                        and not acked, "no matching active lease")
        self.query("UPDATE events SET acked=1 WHERE tenant=? AND seq=?", seq)
        return {"seq": seq}

    def write(self, route, token, data):
        request = encode(data)
        receipt = self.query("""SELECT route,request,status,response FROM receipts
                                WHERE tenant=? AND token=?""", token).fetchone()
        if receipt:
            conflict_unless(receipt[:2] == (route, request), "idempotency conflict")
            return receipt[2], json.loads(receipt[3])

        inv = self.inventory()
        if route in ("/claim", "/ack"):
            fn = self.claim if route == "/claim" else self.ack
            response = fn(inv.now, **data)
        else:
            actions = {
                "/clock": inv.clock, "/receive": inv.receive, "/move": inv.move,
                "/orders": inv.place, "/cancel": inv.close,
                "/ship": lambda **args: inv.process(**args, shipping=True),
                "/return": lambda **args: inv.process(**args, shipping=False),
            }
            response = actions[route](**data)
            if route == "/clock":
                for order in response["expired"]:
                    self.append("expire", order, inv.now)
            else:
                kind = "order" if route == "/orders" else route[1:]
                self.append(kind, data.get("id"), inv.now)
            self.query("UPDATE tenants SET state=?2 WHERE tenant=?1", encode(inv.snapshot()))
        self.query("INSERT INTO receipts VALUES (?,?,?,?,?,?)", token, route,
                   request, 200, encode(response))
        return 200, response


def transact(filename, tenant, route, params, key=None):
    # Never initialize or write a different database if this path changes while running.
    uri = Path(filename).absolute().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=30)) as db, db:
        db.execute("BEGIN" if key is None else "BEGIN IMMEDIATE")
        if signature(db) != (APPLICATION_ID, 1, SCHEMA):
            raise sqlite3.DatabaseError("database format changed")
        tx = Transaction(db, tenant)
        if key is None:
            return 200, tx.read(route, params)
        return tx.write(route, key, params)
