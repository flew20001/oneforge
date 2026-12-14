"""本地维修工单，Python 3.10+。"""
import argparse
import csv
import io
import json
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

APP_ID = 0x52455031
TABLE = """CREATE TABLE jobs(
    id INTEGER PRIMARY KEY,
    customer TEXT NOT NULL,
    issue TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0 CHECK(done IN (0,1))
)"""


def verify(conn):
    app_id = conn.execute("PRAGMA application_id").fetchone()[0]
    schema = conn.execute("SELECT sql FROM sqlite_master").fetchall()
    if app_id != APP_ID or schema != [(TABLE,)]:
        raise ValueError("无法确认这是修理簿专用数据库。请指定新的文件名或恢复备份。")


def prepare(path):
    if not path.exists():
        path.touch(exist_ok=False)
    if path.stat().st_size:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
            verify(conn)
        return
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(TABLE)
        conn.execute(f"PRAGMA application_id={APP_ID}")


def job(row):
    return dict(id=row[0], customer=row[1], issue=row[2], done=bool(row[3]))


def csv_value(value):
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


class Handler(BaseHTTPRequestHandler):
    def reply(self, value, status=200, mime="application/json; charset=utf-8"):
        if not isinstance(value, bytes):
            value = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(value)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'")
        if mime.startswith("text/csv"):
            self.send_header("Content-Disposition", 'attachment; filename="open.csv"')
        self.end_headers()
        self.wfile.write(value)

    def handle_request(self):
        hosts = {f"{host}:{self.server.server_port}" for host in ("localhost", "127.0.0.1")}
        host = self.headers.get("Host")
        if host not in hosts or self.headers.get("Origin", "http://" + host) != "http://" + host:
            return self.reply({"error": "仅允许本机同源访问"}, 403)
        try:
            route = urlsplit(self.path).path
            if self.command == "GET" and route == "/":
                return self.reply(self.server.page, mime="text/html; charset=utf-8")
            if self.command == "GET" and route in ("/api/jobs", "/open.csv"):
                with self.database("ro") as conn:
                    verify(conn)
                    rows = [job(row) for row in conn.execute("SELECT * FROM jobs ORDER BY id DESC")]
                if route == "/api/jobs":
                    return self.reply(rows)
                out = io.StringIO(newline="")
                writer = csv.writer(out)
                writer.writerow(["id", "customer", "issue", "done"])
                for row in rows:
                    if not row["done"]:
                        writer.writerow([row["id"], csv_value(row["customer"]), csv_value(row["issue"]), 0])
                return self.reply(out.getvalue().encode("utf-8-sig"), mime="text/csv; charset=utf-8")
            if self.command == "POST":
                return self.post(route)
            self.reply({"error": "地址不存在"}, 404)
        except (ValueError, UnicodeError, RecursionError):
            self.reply({"error": "请检查请求内容和数据库格式"}, 400)
        except sqlite3.Error:
            self.reply({"error": "数据库暂不可用，请检查文件或稍后重试"}, 503)

    def database(self, mode):
        return closing(sqlite3.connect(self.server.db.as_uri() + "?mode=" + mode, uri=True))

    def post(self, route):
        if route == "/api/jobs":
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 32768:
                return self.reply({"error": "缺少数据或数据过长"}, 400)
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            fields = []
            for name, limit in [("customer", 80), ("issue", 1000)]:
                raw = data.get(name) if isinstance(data, dict) else None
                if not isinstance(raw, str) or not 1 <= len(raw.strip()) <= limit or "\0" in raw:
                    return self.reply({"error": "请填写客户和故障说明，分别限 80 和 1000 字"}, 400)
                raw.encode()
                fields.append(raw.strip())
            with self.database("rw") as conn, conn:
                conn.execute("BEGIN IMMEDIATE")
                verify(conn)
                key = conn.execute("INSERT INTO jobs(customer,issue) VALUES (?,?)", fields).lastrowid
            return self.reply(dict(id=key, customer=fields[0], issue=fields[1], done=False), 201)
        parts = route.split("/")
        if len(parts) == 5 and parts[:3] == ["", "api", "jobs"] and parts[4] == "done":
            key = parts[3]
            if key.isascii() and key.isdecimal() and int(key) < 2**63:
                with self.database("rw") as conn, conn:
                    conn.execute("BEGIN IMMEDIATE")
                    verify(conn)
                    conn.execute("UPDATE jobs SET done=1 WHERE id=? AND done=0", (key,))
                    row = conn.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
                if row:
                    return self.reply(job(row))
        self.reply({"error": "找不到对应工单"}, 404)

    do_GET = do_POST = handle_request


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="修理簿 · 本地维修工单")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=Path("jobs.db"))
    args = parser.parse_args()
    try:
        with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
            server.page = Path(__file__).with_name("index.html").read_bytes()
            server.db = args.db.resolve()
            prepare(server.db)
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, sqlite3.Error, ValueError, OverflowError) as exc:
        parser.error(f"无法启动，请检查端口和数据库路径。{exc}")