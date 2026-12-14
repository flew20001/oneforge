"""Run the loopback-only RelayOps HTTP server."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sqlite3
from urllib.parse import unquote

from contract import CLERK, POSTS, Problem, decode, require
from fulfillment import Service
from store import initialize, transaction


class Server(ThreadingHTTPServer):
    request_queue_size = 128


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Do not block an unattended process on an unread logging pipe.
        pass

    def header(self, name, status):
        values = self.headers.get_all(name, [])
        require(len(values) == 1 and values[0].strip(), status, f"expected one {name}")
        return values[0].strip()

    def parse_body(self, path):
        size = self.header("Content-Length", 400)
        require(size.isascii() and size.isdigit() and "Transfer-Encoding" not in self.headers,
                reason="invalid body framing")
        try:
            length = int(size)
            raw = self.rfile.read(length)
        except (ValueError, OverflowError):
            raise Problem(400, "invalid length") from None
        require(len(raw) == length, reason="incomplete body")
        return decode(path, raw)

    def dispatch(self):
        tenant = self.header("X-Tenant", 403)
        role = self.header("X-Role", 403)
        require(tenant in ("red", "blue") and role in ("owner", "clerk", "viewer"),
                403, "unknown tenant or role")
        path, _, query = self.path.partition("?")
        path = unquote(path)
        if self.command == "POST":
            require(path in POSTS, 404, "unknown route")
            require(role == "owner" or (role == "clerk" and path in CLERK),
                    403, "insufficient privileges")
            key = self.header("Idempotency-Key", 400)
            body = self.parse_body(path)
            with transaction(self.server.file, True) as db:
                status, response = Service(db, tenant).post(path, key, body)
            return status, response, "application/json"
        with transaction(self.server.file, False) as db:
            response = Service(db, tenant).get(path, query)
        if path == "/orders.csv":
            return 200, response, "text/csv"
        return 200, json.dumps(response), "application/json"

    def handle_request(self):
        try:
            status, response, content_type = self.dispatch()
        except Problem as error:
            status, response, content_type = error.status, json.dumps({"error": str(error)}), "application/json"
        except sqlite3.Error:
            status, response, content_type = 503, '{"error":"database unavailable"}', "application/json"
        data = response.encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            # The client can retry with the same key if a committed response was lost.
            pass

    do_GET = do_POST = handle_request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--db", required=True, type=Path)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be 0..65535")
    try:
        initialize(args.db)
        with Server(("127.0.0.1", args.port), Handler) as server:
            server.file = args.db
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (sqlite3.Error, ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
