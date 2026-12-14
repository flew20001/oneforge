"""RelayOps loopback server. Run with python app.py --port 0 --db FILE."""

import argparse
import sqlite3
import sys
import traceback
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

from contract import CLERK_ROUTES, SCHEMAS, Problem, decode, require, validate
from service import Service, connect, encode, initialize


class Server(ThreadingHTTPServer):
    request_queue_size = 128

    def __init__(self, port, path):
        self.database = path
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Avoid logging order IDs or flooding a supervisor's stderr pipe.
        pass

    def header(self, name):
        values = self.headers.get_all(name, [])
        return values[0].strip() if len(values) == 1 else ""

    def payload(self):
        size = self.header("Content-Length")
        require(size.isascii() and size.isdecimal() and "Transfer-Encoding" not in self.headers,
                "Expected a body with Content-Length")
        try:
            length = int(size)
            require(0 < length <= sys.maxsize, "Invalid body length")
            body = self.rfile.read(length)
        except (ValueError, OverflowError, MemoryError):
            raise Problem(400, "Invalid body length") from None
        require(len(body) == length, "Incomplete request")
        return decode(body)

    def execute(self):
        tenant, role = self.header("X-Tenant"), self.header("X-Role")
        require(tenant in ("red", "blue") and role in ("owner", "clerk", "viewer"),
                "Unrecognized tenant or role", 403)
        path, _, query = self.path.partition("?")
        route = unquote(path)
        write = self.command == "POST"
        if write:
            require(route in SCHEMAS, "Unknown route", 404)
            require(role == "owner" or (role == "clerk" and route in CLERK_ROUTES),
                    "Forbidden", 403)
            key = self.header("Idempotency-Key")
            require(key and not query, "Key required and query parameters forbidden")
            payload = self.payload()
            validate(route, payload)
        else:
            require(self.command == "GET", "Unknown route", 404)

        # The context manager commits only after the response has been built.
        # A read transaction also pins one snapshot for multi-query reports.
        with closing(connect(self.server.database)) as db, db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            service = Service(db, tenant)
            if write:
                status, result = service.post(key, route, payload)
            else:
                value = service.get(route, query)
                if route == "/orders.csv":
                    return 200, "text/csv", value
                status, result = 200, encode(value)
            return status, "application/json", result

    def respond(self):
        try:
            status, media, data = self.execute()
        except Problem as exc:
            status, media, data = exc.status, "application/json", encode({"error": str(exc)})
        except sqlite3.OperationalError as exc:
            traceback.print_exc()
            status = 503 if exc.sqlite_errorcode in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) else 500
            media, data = "application/json", encode({"error": "Database unavailable"})
        except Exception:
            traceback.print_exc()
            status, media, data = 500, "application/json", encode({"error": "Internal error"})

        body = data.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", media + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_GET = do_POST = do_HEAD = do_DELETE = do_PATCH = do_PUT = do_OPTIONS = respond


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--db", required=True)
    options = parser.parse_args()
    initialize(options.db)
    with Server(options.port, options.db) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
