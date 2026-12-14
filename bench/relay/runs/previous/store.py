"""SQLite storage. A fresh connection and one transaction per request."""
import json
import sqlite3
from pathlib import Path
from contextlib import closing, contextmanager

from contract import require


APP_ID = 0x524C594F
VERSION = 1
SCHEMA = [
    """CREATE TABLE clocks (
        tenant TEXT PRIMARY KEY, tick TEXT NOT NULL, seq INTEGER NOT NULL)""",
    """CREATE TABLE lots (
        tenant TEXT, sku TEXT, lot TEXT, expiry TEXT NOT NULL,
        PRIMARY KEY(tenant,sku,lot))""",
    """CREATE TABLE stock (
        tenant TEXT, wh TEXT, sku TEXT, lot TEXT, on_hand INTEGER NOT NULL,
        held INTEGER NOT NULL, CHECK (on_hand>=held AND held>=0),
        PRIMARY KEY(tenant,wh,sku,lot),
        FOREIGN KEY(tenant,sku,lot) REFERENCES lots(tenant,sku,lot))""",
    """CREATE TABLE orders (
        tenant TEXT, id TEXT, body TEXT NOT NULL, PRIMARY KEY(tenant,id))""",
    """CREATE TABLE events (
        tenant TEXT, seq INTEGER, kind TEXT NOT NULL, order_id TEXT, tick TEXT NOT NULL,
        worker TEXT, attempt INTEGER DEFAULT 0, deadline TEXT, acked INTEGER DEFAULT 0,
        PRIMARY KEY(tenant,seq))""",
    """CREATE TABLE responses (
        tenant TEXT, key TEXT, path TEXT, payload TEXT, status INTEGER, body TEXT,
        PRIMARY KEY(tenant,key))""",
]


@contextmanager
def transaction(file, write):
    with closing(sqlite3.connect(file, timeout=30, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        if not write:
            db.execute("PRAGMA query_only=ON")
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db


def initialize(file):
    with transaction(file, True) as db:
        app = db.execute("PRAGMA application_id").fetchone()[0]
        version = db.execute("PRAGMA user_version").fetchone()[0]
        tables = [row[0] for row in db.execute(
            "SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY rowid")]
        if not app and not version and not tables and Path(file).stat().st_size == 0:
            for statement in SCHEMA:
                db.execute(statement)
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute(f"PRAGMA user_version={VERSION}")
            db.executemany("INSERT INTO clocks VALUES (?, '0', 0)", [("red",), ("blue",)])
        elif (app, version, tables) != (APP_ID, VERSION, SCHEMA):
            raise ValueError("unrecognized database or schema version")


class Store:
    def __init__(self, db, tenant):
        self.db = db
        self.tenant = tenant
        self.now, self.seq = self.run("SELECT tick,seq FROM clocks WHERE tenant=?").fetchone()
        self.now = int(self.now)

    def run(self, sql, *params):
        return self.db.execute(sql, (self.tenant, *params))

    def post(self, path, key, body):
        payload = json.dumps(body, sort_keys=True, separators=(",", ":"))
        prior = self.run("SELECT * FROM responses WHERE tenant=? AND key=?", key).fetchone()
        if prior:
            require(prior["path"] == path and prior["payload"] == payload, 409,
                    "idempotency key already used")
            return prior["status"], prior["body"]
        result = self.mutate(path, body)
        response = json.dumps(result)
        self.run("INSERT INTO responses VALUES (?,?,?,?,?,?)", key, path, payload, 200, response)
        return 200, response

    def order(self, oid):
        row = self.run("SELECT body FROM orders WHERE tenant=? AND id=?", oid).fetchone()
        require(row, 404, "unknown order")
        return json.loads(row[0])

    def orders(self):
        for row in self.run("SELECT body FROM orders WHERE tenant=? ORDER BY id"):
            yield json.loads(row[0])

    def save_order(self, order, kind):
        self.run("""INSERT INTO orders VALUES (?,?,?)
                    ON CONFLICT(tenant,id) DO UPDATE SET body=excluded.body""",
                 order["id"], json.dumps(order))
        self.emit(kind, order["id"])
        return order

    def save_clock(self):
        self.db.execute("UPDATE clocks SET tick=?, seq=? WHERE tenant=?",
                        (str(self.now), self.seq, self.tenant))

    def emit(self, kind, oid=None):
        self.seq += 1
        self.run("INSERT INTO events(tenant,seq,kind,order_id,tick) VALUES (?,?,?,?,?)",
                 self.seq, kind, oid, str(self.now))
        self.save_clock()

    def stock(self, sku=None):
        sql = """SELECT wh,sku,lot,expiry,on_hand,held FROM stock JOIN lots USING(tenant,sku,lot)
                 WHERE tenant=? AND on_hand>0"""
        params = ()
        if sku is not None:
            sql += " AND sku=?"
            params = (sku,)
        for row in self.run(sql + " ORDER BY wh,sku,lot", *params):
            expiry = int(row["expiry"])
            free = row["on_hand"] - row["held"] if expiry > self.now else 0
            yield dict(row, expiry=expiry, free=free)

    def add_stock(self, wh, sku, lot, qty):
        self.run("""INSERT INTO stock VALUES (?,?,?,?,?,0)
                    ON CONFLICT(tenant,wh,sku,lot) DO UPDATE SET on_hand=on_hand+excluded.on_hand""",
                 wh, sku, lot, qty)

    def adjust(self, wh, sku, lot, physical, held):
        self.db.execute("""UPDATE stock SET on_hand=on_hand+?, held=held+?
                           WHERE tenant=? AND wh=? AND sku=? AND lot=?""",
                        (physical, held, self.tenant, wh, sku, lot))

    def receive(self, wh, sku, lot, qty, expiry):
        require(expiry > self.now, 409, "lot expired")
        previous = self.run("SELECT expiry FROM lots WHERE tenant=? AND sku=? AND lot=?",
                            sku, lot).fetchone()
        require(not previous or int(previous[0]) == expiry, 409, "lot expiry mismatch")
        if not previous:
            self.run("INSERT INTO lots VALUES (?,?,?,?)", sku, lot, str(expiry))
        self.add_stock(wh, sku, lot, qty)
        self.emit("receive")
        return {"received": qty}

    def move(self, src, dst, sku, lot, qty):
        row = self.run("""SELECT expiry,on_hand-held FROM stock JOIN lots USING(tenant,sku,lot)
                          WHERE tenant=? AND wh=? AND sku=? AND lot=? AND on_hand>0""",
                       src, sku, lot).fetchone()
        require(row, 404, "unknown source lot")
        require(int(row[0]) > self.now and row[1] >= qty, 409, "stock unavailable")
        self.adjust(src, sku, lot, -qty, 0)
        self.add_stock(dst, sku, lot, qty)
        self.emit("move")
        return {"moved": qty}
