"""Request validation. All checks here are independent of database state."""

import json
import re
from urllib.parse import parse_qs


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def require(condition, message="Invalid request", status=400):
    if not condition:
        raise Problem(status, message)


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON field")
    return obj


def bad_constant(name):
    raise Problem(400, "Invalid JSON constant")


def decode(raw):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_constant=bad_constant)
    except (ValueError, RecursionError):
        raise Problem(400, "Malformed JSON or UTF-8") from None


def identifier(value):
    require(type(value) is str and re.fullmatch(r"[a-zA-Z0-9._-]{1,48}", value),
            "Invalid identifier")


def integer(value, minimum=0, maximum=None):
    require(type(value) is int and minimum <= value and
            (maximum is None or value <= maximum), "Integer required or out of range")


def positive(value):
    integer(value, 1)


def count(value):
    integer(value, 1, 1_000_000)


def limit(value):
    integer(value, 1, 100)


def fields(obj, rules):
    require(type(obj) is dict and obj.keys() == rules.keys(), "Wrong object fields")
    for name, check in rules.items():
        check(obj[name])


def distinct_rows(rows, key, rules):
    require(type(rows) is list and rows, "Expected nonempty list")
    seen = set()
    for row in rows:
        fields(row, rules)
        require(row[key] not in seen, "Duplicate line")
        seen.add(row[key])


def items(rows):
    distinct_rows(rows, "line", dict(line=identifier, qty=count))


def lines(rows):
    distinct_rows(rows, "id", dict(id=identifier, sku=identifier, qty=count, price=count))


SCHEMAS = {
    "/clock": dict(now=integer),
    "/receive": dict(wh=identifier, sku=identifier, lot=identifier, qty=count, expiry=integer),
    "/move": dict(src=identifier, dst=identifier, sku=identifier, lot=identifier, qty=count),
    "/orders": dict(id=identifier, until=integer, discount=integer, lines=lines),
    "/ship": dict(id=identifier, items=items),
    "/return": dict(id=identifier, items=items),
    "/cancel": dict(id=identifier),
    "/claim": dict(worker=identifier, limit=limit, ttl=count),
    "/ack": dict(worker=identifier, seq=positive, attempt=positive),
}
CLERK_ROUTES = {"/orders", "/ship", "/cancel", "/return"}


def validate(route, payload):
    fields(payload, SCHEMAS[route])
    if route == "/orders":
        gross = sum(line["qty"] * line["price"] for line in payload["lines"])
        require(payload["discount"] <= gross, "Discount exceeds gross")
    elif route == "/move":
        require(payload["src"] != payload["dst"], "Warehouses must differ")


def pagination(query):
    try:
        args = parse_qs(query, keep_blank_values=True, strict_parsing=True)
        require(args.keys() <= {"after", "limit"}, "Unknown parameter")
        for values in args.values():
            require(len(values) == 1 and re.fullmatch("[0-9]+", values[0]),
                    "Expected one decimal integer")
        after = int(args.get("after", ["0"])[0])
        size = int(args.get("limit", ["100"])[0])
        limit(size)
        return after, size
    except ValueError:
        raise Problem(400, "Invalid query") from None
