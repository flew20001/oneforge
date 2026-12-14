BEGIN IMMEDIATE;

-- Store ticks as decimal text so later arithmetic is exact even beyond int64.
CREATE TABLE IF NOT EXISTS clocks (
    tenant TEXT PRIMARY KEY,
    tick TEXT NOT NULL
);
INSERT OR IGNORE INTO clocks VALUES ('red','0'), ('blue','0');

CREATE TABLE IF NOT EXISTS responses (
    tenant TEXT, key TEXT, route TEXT NOT NULL, body TEXT NOT NULL,
    status INTEGER NOT NULL, result TEXT NOT NULL,
    PRIMARY KEY (tenant, key)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS lots (
    tenant TEXT, sku TEXT, lot TEXT, expiry TEXT NOT NULL,
    PRIMARY KEY (tenant, sku, lot)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS stock (
    tenant TEXT, sku TEXT, wh TEXT, lot TEXT,
    on_hand INTEGER NOT NULL CHECK (on_hand >= 0),
    held INTEGER NOT NULL DEFAULT 0 CHECK (held BETWEEN 0 AND on_hand),
    PRIMARY KEY (tenant, sku, wh, lot),
    FOREIGN KEY (tenant, sku, lot) REFERENCES lots (tenant, sku, lot)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS orders (
    tenant TEXT, id TEXT, open_until TEXT, document TEXT NOT NULL,
    PRIMARY KEY (tenant, id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS deadlines ON orders(tenant, length(open_until), open_until, id)
    WHERE open_until IS NOT NULL;

CREATE TABLE IF NOT EXISTS events (
    tenant TEXT, seq INTEGER, kind TEXT NOT NULL, order_id TEXT, tick TEXT NOT NULL,
    worker TEXT, attempt INTEGER NOT NULL DEFAULT 0, lease_end TEXT,
    acked INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant, seq)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS pending ON events(tenant, seq) WHERE acked = 0;
COMMIT;
