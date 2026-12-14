"""A local repair log. Run python app.py --help for command-line options."""
import argparse
import csv
import io
import json
import re
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


def csv_cell(value):
    # Prevent formulas when opening untrusted text in a spreadsheet.
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


class JobHandler(BaseHTTPRequestHandler):
    def reply(self, code, data, mime="application/json", filename=None):
        if mime == "application/json":
            data = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def read_job(self):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("请使用 application/json")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 32768:
                raise ValueError()
            obj = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(obj, dict):
                raise ValueError()
        except (ValueError, RecursionError):
            raise ValueError("JSON 格式有误或内容过长") from None
        values = []
        for key, label, limit in (("customer", "客户", 80), ("issue", "故障描述", 1000)):
            s = obj.get(key)
            if not isinstance(s, str) or not 1 <= len(s.strip()) <= limit or "\0" in s:
                raise ValueError(f"{label}需要填写 1 到 {limit} 个字符")
            s.encode("utf-8")
            values.append(s.strip())
        return values

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def dispatch(self, method):
        path = urlsplit(self.path).path
        if method == "GET" and path == "/":
            return self.reply(200, self.server.page, "text/html")
        try:
            with closing(sqlite3.connect(self.server.db)) as con:
                con.row_factory = sqlite3.Row
                if method == "GET" and path == "/open.csv":
                    buf = io.StringIO(newline="")
                    writer = csv.writer(buf)
                    writer.writerow(["id", "customer", "issue", "done"])
                    for row in con.execute("SELECT id, customer, issue, done FROM jobs WHERE done=0 ORDER BY id DESC"):
                        writer.writerow(map(csv_cell, row))
                    return self.reply(200, buf.getvalue().encode("utf-8-sig"), "text/csv", "open.csv")
                if method == "GET" and path == "/api/jobs":
                    rows = con.execute("SELECT * FROM jobs ORDER BY done, id DESC")
                    return self.reply(200, [dict(r, done=bool(r["done"])) for r in rows])
                if method == "POST":
                    origin = self.headers.get("Origin")
                    if origin and origin != "http://" + self.headers.get("Host", ""):
                        return self.reply(403, {"error": "禁止跨站操作"})
                    match = re.fullmatch(r"/api/jobs/([0-9]{1,19})/done", path)
                    with con:
                        if path == "/api/jobs":
                            values = self.read_job()
                            job_id = con.execute("INSERT INTO jobs (customer,issue) VALUES (?,?)", values).lastrowid
                            status = 201
                        elif match and int(match[1]) < 2**63:
                            job_id = int(match[1])
                            con.execute("UPDATE jobs SET done=1 WHERE id=?", (job_id,))
                            status = 200
                        else:
                            return self.reply(404, {"error": "找不到该资源"})
                        row = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
                    if row:
                        return self.reply(status, dict(row, done=bool(row["done"])))
        except UnicodeError:
            return self.reply(400, {"error": "请使用有效的 Unicode 字符"})
        except ValueError as exc:
            return self.reply(400, {"error": str(exc)})
        except sqlite3.Error:
            return self.reply(500, {"error": "无法读写数据库，请稍后重试"})
        self.reply(404, {"error": "找不到该资源"})


def main():
    parser = argparse.ArgumentParser(description="本地维修工单")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="jobs.db")
    parser.add_argument("--host", default="127.0.0.1", help="仅在可信局域网内使用 0.0.0.0 供手机访问")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db)) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY,
            customer TEXT NOT NULL,
            issue TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        )""")
    with ThreadingHTTPServer((args.host, args.port), JobHandler) as server:
        server.db = args.db
        server.page = Path(__file__).with_name("index.html").read_bytes()
        print(f"http://{args.host}:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
