"""Validate all syntax and immutable request constraints before receipt lookup."""
import json
import re


class Rejection(Exception):
    def __init__(self, status, reason):
        self.status = status
        super().__init__(reason)


def require(condition, status=400, message="invalid request"):
    if not condition:
        raise Rejection(status, message)


def identifier(value):
    require(type(value) is str and re.fullmatch(r"[a-zA-Z0-9_.-]{1,48}", value),
            400, "invalid identifier")


def integer(value, low=0, high=None):
    require(type(value) is int and value >= low and (high is None or value <= high),
            400, "invalid integer or range")


def count(value):
    integer(value, 1, 1_000_000)


def positive(value):
    integer(value, 1)


def page_size(value):
    integer(value, 1, 100)


def validate(obj, schema):
    require(type(obj) is dict and obj.keys() == schema.keys(), 400, "wrong fields")
    for name, check in schema.items():
        check(obj[name])


def batch(unique, **schema):
    def check(values):
        require(type(values) is list and values, 400, "expected a nonempty list")
        seen = set()
        for row in values:
            validate(row, schema)
            require(row[unique] not in seen, 400, "duplicate line")
            seen.add(row[unique])
    return check


ITEMS = batch("line", line=identifier, qty=count)
LINES = batch("id", id=identifier, sku=identifier, qty=count, price=count)
SCHEMAS = {
    "/clock": dict(now=integer),
    "/receive": dict(wh=identifier, sku=identifier, lot=identifier, qty=count, expiry=integer),
    "/move": dict(src=identifier, dst=identifier, sku=identifier, lot=identifier, qty=count),
    "/orders": dict(id=identifier, until=integer, discount=integer, lines=LINES),
    "/ship": dict(id=identifier, items=ITEMS),
    "/cancel": dict(id=identifier),
    "/return": dict(id=identifier, items=ITEMS),
    "/claim": dict(worker=identifier, limit=page_size, ttl=count),
    "/ack": dict(worker=identifier, seq=positive, attempt=positive),
}
CLERK = {"/orders", "/ship", "/cancel", "/return"}


def unique_object(pairs):
    obj = dict(pairs)
    require(len(pairs) == len(obj), 400, "duplicate JSON field")
    return obj


def parse(route, raw):
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, RecursionError):
        raise Rejection(400, "malformed JSON") from None
    validate(data, SCHEMAS[route])
    if route == "/move":
        require(data["src"] != data["dst"], 400, "same warehouse")
    if route == "/orders":
        gross = sum(row["qty"] * row["price"] for row in data["lines"])
        require(data["discount"] <= gross, 400, "discount exceeds gross")
    return data
