"""RelayOps local HTTP adapter."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import sqlite3
from urllib.parse import parse_qsl, unquote

from store import encode, setup, transact
from validation import CLERK, SCHEMAS, Rejection, identifier, page_size, parse, require


def read_params(path, query):
    if path == "/events":
        params = dict(after=0, limit=100)
        try:
            pairs = parse_qsl(query, strict_parsing=True, keep_blank_values=True)
            require(len(pairs) == len(dict(pairs)))
            for key, value in pairs:
                require(key in params and re.fullmatch("[0-9]+", value))
                params[key] = int(value)
        except ValueError:
            raise Rejection(400, "bad event query") from None
        page_size(params["limit"])
        return params
    if re.fullmatch("/orders/[^/]+", path):
        order_id = unquote(path[8:])
        identifier(order_id)
        params = {"id": order_id}
    else:
        require(path in ("/stock", "/orders.csv", "/summary"), 404, "unknown route")
        params = {}
    require(not query)
    return params


class LocalServer(ThreadingHTTPServer):
    request_queue_size = 128


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def unique_header(self, name):
        values = self.headers.get_all(name, [])
        return values[0].strip() if len(values) == 1 else ""

    def dispatch(self):
        tenant = self.unique_header("X-Tenant")
        role = self.unique_header("X-Role")
        require(tenant in ("red", "blue") and role in ("owner", "viewer", "clerk"),
                403, "untrusted labels")
        path, _, query = self.path.partition("?")
        key = None
        if self.command == "GET":
            params = read_params(path, query)
        else:
            require(self.command == "POST" and path in SCHEMAS, 404, "unknown route")
            require(role == "owner" or (role == "clerk" and path in CLERK),
                    403, "role cannot perform this operation")
            key = self.unique_header("Idempotency-Key")
            require(key, 400, "missing idempotency key")
            require(not query and "Transfer-Encoding" not in self.headers)
            length = self.unique_header("Content-Length")
            require(re.fullmatch("[0-9]+", length), 400, "expected content length")
            try:
                n = int(length)
                raw = bytearray()
                while len(raw) < n:
                    block = self.rfile.read(min(65536, n - len(raw)))
                    require(block, 400, "incomplete body")
                    raw.extend(block)
            except (ValueError, OverflowError, TimeoutError):
                raise Rejection(400, "invalid or incomplete body") from None
            params = parse(path, raw)
        return transact(self.server.database, tenant, path, params, key)

    def do_GET(self):
        try:
            status, result = self.dispatch()
        except Rejection as exc:
            status, result = exc.status, {"error": str(exc)}
        except sqlite3.Error as exc:
            self.log_error("storage error %s", exc)
            status, result = 503, {"error": "storage unavailable"}
        if isinstance(result, str):
            content_type = "text/csv"
            body = result.encode()
        else:
            content_type = "application/json"
            body = encode(result).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_POST = do_DELETE = do_PATCH = do_PUT = do_OPTIONS = do_HEAD = do_GET


def main():
    parser = argparse.ArgumentParser(description="RelayOps offline service")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--db", required=True)
    args = parser.parse_args()
    try:
        if args.db in ("", ":memory:"):
            parser.error("provide a durable SQLite filename")
        setup(args.db)
        with LocalServer(("127.0.0.1", args.port), Handler) as server:
            server.database = args.db
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
