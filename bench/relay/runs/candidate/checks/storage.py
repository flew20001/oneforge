from contextlib import closing
import sqlite3

from support import directory, launch, order, server, stock


def refused(path):
    before = path.read_bytes()
    with launch(path) as process:
        try:
            stdout, _ = process.communicate(timeout=5)
        finally:
            if process.poll() is None:
                process.kill()
        assert not stdout and process.returncode != 0, "unexpected database accepted"
    assert path.read_bytes() == before, "unrelated file changed"


with directory() as folder:
    path = folder / "db.sqlite"
    path.touch()
    with server(path) as s:
        s.call("/receive", stock(2), key="stock")
        s.call("/orders", order("O"))
        before = path.read_bytes()
        view = s.snapshot("O")
        s.call("/receive", stock(2), key="stock")
        s.call("/orders", order("X", qty=2), code=409)
        assert path.read_bytes() == before
    with server(path) as s:
        assert s.snapshot("O") == view and before == path.read_bytes()

    plain = folder / "plain.db"
    plain.write_bytes(b"this unrelated synthetic file must be preserved")
    refused(plain)
    almost = folder / "almost.db"
    with closing(sqlite3.connect(almost)) as conn, conn:
        conn.execute("CREATE TABLE tenants (tenant TEXT PRIMARY KEY, state TEXT NOT NULL)")
        conn.execute("INSERT INTO tenants VALUES ('red','unrelated')")
        conn.execute("CREATE TABLE events (tenant TEXT, seq INTEGER, body TEXT)")
        conn.execute("CREATE TABLE receipts (tenant TEXT, token TEXT, route TEXT)")
        conn.execute("PRAGMA application_id=0x524C5931")
        conn.execute("PRAGMA user_version=1")
    refused(almost)
    clone = folder / "clone.db"
    clone.write_bytes(before)
    with closing(sqlite3.connect(clone)) as conn, conn:
        conn.execute("PRAGMA application_id=0")
    refused(clone)
    with server(path) as s:
        path.write_bytes(clone.read_bytes())
        unrelated = path.read_bytes()
        s.call("/receive", stock(1), code=503)
        assert path.read_bytes() == unrelated
        path.write_bytes(before)
        assert s.snapshot("O") == view

print("Fresh files, inert reads, rejection, restart and unrelated database refusal passed")
