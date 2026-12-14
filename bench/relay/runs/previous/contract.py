"""Wire contract for the offline RelayOps API."""
import json
import re
from urllib.parse import parse_qsl


class Problem(Exception):
    def __init__(self, status, reason):
        self.status = status
        super().__init__(reason)


def require(condition, status=400, reason="invalid request"):
    if not condition:
        raise Problem(status, reason)


def identifier(value):
    require(type(value) is str and re.fullmatch(r"[A-Za-z0-9_.-]{1,48}", value),
            reason="invalid identifier")


def natural(value):
    require(type(value) is int and value >= 0, reason="expected nonnegative integer")


def positive(value):
    natural(value)
    require(value > 0, reason="expected positive integer")


def count(value):
    positive(value)
    require(value <= 1_000_000, reason="count out of range")


def limit(value):
    positive(value)
    require(value <= 100, reason="limit out of range")


def shape(value, fields):
    require(type(value) is dict and value.keys() == fields.keys(),
            reason="expected fields: " + ", ".join(fields))
    for name, check in fields.items():
        check(value[name])


def batch(value, field, validators):
    require(type(value) is list and value, reason="expected nonempty array")
    seen = set()
    for row in value:
        shape(row, validators)
        require(row[field] not in seen, reason="duplicate line")
        seen.add(row[field])


def items(value):
    batch(value, "line", dict(line=identifier, qty=count))


def lines(value):
    batch(value, "id", dict(id=identifier, sku=identifier, qty=count, price=count))


POSTS = {
    "/clock": dict(now=natural),
    "/receive": dict(wh=identifier, sku=identifier, lot=identifier, qty=count, expiry=natural),
    "/move": dict(src=identifier, dst=identifier, sku=identifier, lot=identifier, qty=count),
    "/orders": dict(id=identifier, until=natural, discount=natural, lines=lines),
    "/ship": dict(id=identifier, items=items),
    "/cancel": dict(id=identifier),
    "/return": dict(id=identifier, items=items),
    "/claim": dict(worker=identifier, limit=limit, ttl=count),
    "/ack": dict(worker=identifier, seq=positive, attempt=positive),
}
CLERK = {"/orders", "/ship", "/cancel", "/return"}


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), reason="duplicate JSON field")
    return result


def decode(path, raw):
    try:
        body = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, RecursionError):
        raise Problem(400, "invalid JSON") from None
    shape(body, POSTS[path])
    if path == "/move":
        require(body["src"] != body["dst"], reason="identical warehouses")
    if path == "/orders":
        gross = sum(line["qty"] * line["price"] for line in body["lines"])
        require(body["discount"] <= gross, reason="discount exceeds gross")
    return body


def pagination(query):
    try:
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise Problem(400, "invalid pagination") from None
    args = {"after": 0, "limit": 100}
    seen = set()
    for key, value in pairs:
        require(key in args and key not in seen and re.fullmatch("[0-9]+", value),
                reason="invalid pagination")
        seen.add(key)
        try:
            args[key] = int(value)
        except ValueError:
            raise Problem(400, "invalid integer") from None
    limit(args["limit"])
    return args["after"], args["limit"]
