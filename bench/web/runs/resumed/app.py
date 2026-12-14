"""本地维修工单服务。"""
import argparse
from contextlib import closing
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit, parse_qs

PAGE = Path(__file__).with_name("index.html").read_bytes()
APP_ID = 0x4A4F4231
SCHEMA = """CREATE TABLE jobs (
    id INTEGER PRIMARY KEY,
    customer TEXT NOT NULL,
    issue TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0 CHECK(done IN (0, 1))
)"""


def prepare(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        owner = db.execute("PRAGMA application_id").fetchone()[0]
        schema = db.execute("SELECT sql FROM sqlite_master").fetchall()
        if not owner and not schema and not path.stat().st_size:
            db.execute(SCHEMA)
            db.execute(f"PRAGMA application_id={APP_ID}")
        elif owner != APP_ID or schema != [(SCHEMA,)]:
            raise ValueError("文件不属于本应用，请指定新文件或已有的维修工单库")


def job(row):
    return dict(id=row[0], customer=row[1], issue=row[2], done=bool(row[3]))


def export(rows):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["id", "customer", "issue", "done"])
    for key, name, issue, _ in rows:
        # 避免电子表格将用户输入解释成公式。
        writer.writerow([key, *("'" + s if s.startswith(("=", "+", "-", "@")) else s
                               for s in (name, issue)), 0])
    return out.getvalue().encode("utf-8-sig")


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, content, kind="application/json"):
        if not isinstance(content, bytes):
            content = json.dumps(content, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        if kind == "text/csv":
            self.send_header("Content-Disposition", 'attachment; filename="open.csv"')
        self.end_headers()
        self.wfile.write(content)

    def fields(self):
        size = int(self.headers.get("Content-Length", 0))
        if not 0 < size <= 65536:
            raise ValueError
        data = json.loads(self.rfile.read(size).decode())
        values = []
        for key, limit in (("customer", 100), ("issue", 3000)):
            val = data.get(key) if isinstance(data, dict) else None
            if not isinstance(val, str) or not 0 < len(val.strip()) <= limit or "\0" in val:
                raise ValueError
            values.append(val.strip().encode().decode())
        return values

    def dispatch(self, db):
        url = urlsplit(self.path)
        if self.command == "GET":
            if url.path == "/":
                return 200, PAGE, "text/html"
            if url.path == "/open.csv":
                return 200, export(db.execute("SELECT * FROM jobs WHERE done=0 ORDER BY id DESC")), "text/csv"
            if url.path == "/api/jobs":
                q = parse_qs(url.query).get("q", [""])[0].strip().casefold()
                rows = db.execute("SELECT * FROM jobs ORDER BY id DESC")
                return 200, [job(r) for r in rows if any(q in str(x).casefold() for x in r[:3])]
        else:
            if url.path == "/api/jobs":
                key = db.execute("INSERT INTO jobs(customer, issue) VALUES(?, ?)", self.fields()).lastrowid
                return 201, job(db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone())
            match = re.fullmatch(r"/api/jobs/([0-9]{1,19})/(done|reopen)", url.path)
            if match:
                key, action = match.groups()
                db.execute("UPDATE jobs SET done=? WHERE id=?", (action == "done", key))
                row = db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
                if row:
                    return 200, job(row)
        return 404, {"error": "工单或路径不存在"}

    def do_GET(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        if host not in (f"localhost:{port}", f"127.0.0.1:{port}") or self.headers.get("Origin", f"http://{host}") != f"http://{host}":
            return self.reply(403, {"error": "仅允许本机同源访问"})
        try:
            with closing(sqlite3.connect(self.server.database)) as db, db:
                result = self.dispatch(db)
        except (ValueError, RecursionError):
            result = 400, {"error": "请填写客户和故障描述，分别限 100 和 3000 字"}
        except sqlite3.Error:
            result = 503, {"error": "无法访问数据库，请检查文件权限后重试"}
        self.reply(*result)

    do_POST = do_GET


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000, choices=None)
    parser.add_argument("--db", type=Path, default=Path("jobs.db"))
    args = parser.parse_args()
    try:
        with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
            server.database = args.db.resolve()
            prepare(server.database)
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    except (OSError, ValueError, OverflowError, sqlite3.Error) as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        pass
