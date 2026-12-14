"""Formula syntax and lossless reference rewrites. Positions are (column, row)."""
import math
import re
from dataclasses import dataclass
from enum import Enum

LIMITS = (18278, 1_000_000)
ADDRESS = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,5}|1000000)")
POINT = r"(\$?)([A-Z]{1,3})(\$?)([1-9][0-9]{0,6})"
REFERENCE = re.compile(r"(?:(\w+)\s*!\s*)?" + POINT + r"(?:\s*:\s*" + POINT + r")?")
TOKEN = re.compile(r'\s+|"(?:[^"]|"")*"|#REF!|[0-9]+(?:\.[0-9]*)?|\.[0-9]+|[A-Za-z]+|<>|<=|>=|[(),&+\-*/^=<>]')
AGG = {"SUM", "COUNT", "AVERAGE", "MIN", "MAX"}
PRIORITY = {op: rank for rank, level in enumerate((
    "= <> < <= > >=", "&", "+ -", "* /", "u+ u-", "^"
)) for op in level.split()}


class Error(Enum):
    REF = "#REF!"
    DIV = "#DIV/0!"
    VALUE = "#VALUE!"
    CYCLE = "#CYCLE!"


def require(condition):
    if not condition:
        raise ValueError("invalid request")


def column(n):
    letters = ""
    while n:
        n, i = divmod(n - 1, 26)
        letters = chr(i + 65) + letters
    return letters


def position(letters, digits):
    n = 0
    for c in letters:
        n = n * 26 + ord(c) - 64
    r = int(digits)
    require(r <= LIMITS[1])
    return n, r


def address(s):
    m = ADDRESS.fullmatch(s)
    require(m)
    return position(*m.groups())


def valid(point):
    return all(1 <= x <= limit for x, limit in zip(point, LIMITS))


def ascending(a, b):
    return a[0] <= b[0] and a[1] <= b[1]


@dataclass(slots=True)
class Ref:
    match: re.Match
    sheet: str | None
    points: list

    def shifted(self, offset):
        result = []
        for i, point in enumerate(self.points):
            dest = tuple(x if self.match[2 + i*4 + j*2] else x + offset[j]
                         for j, x in enumerate(point))
            if not valid(dest):
                return None
            result.append(dest)
        return result

    def resized(self, axis, start, delta):
        coords = [p[axis] for p in self.points]
        lo, hi = min(coords), max(coords)
        if delta > 0:
            if lo >= start:
                lo += delta
            if hi >= start:
                hi += delta
            if hi > LIMITS[axis]:
                return None
        else:
            # Deleted interval is [start, stop). Survivors close the gap.
            stop = start - delta
            if start <= lo and hi < stop:
                return None
            if lo >= start:
                lo = max(start, lo + delta)
            if hi >= start:
                hi = max(start - 1, hi + delta)
        ends = (lo, hi) if coords[0] <= coords[-1] else (hi, lo)
        return [(x, p[1]) if axis == 0 else (p[0], x)
                for p, x in zip(self.points, ends)]

    def replacements(self, points):
        m = self.match
        if points is None:
            yield m.start(), m.end(), "#REF!"
            return
        for i, (c, r) in enumerate(points):
            for group, text in ((3 + i*4, column(c)), (5 + i*4, str(r))):
                if m[group] != text:
                    yield *m.span(group), text


@dataclass(slots=True)
class Formula:
    source: str
    tree: object
    refs: list

    def rewrite(self, sheets, transform):
        pieces = []
        cursor = 0
        for ref in self.refs:
            for start, end, replacement in transform(ref):
                pieces.extend((self.source[cursor:start], replacement))
                cursor = end
        if not pieces:
            return self
        pieces.append(self.source[cursor:])
        return parse("".join(pieces), sheets, internal=True)


def tokens(source, sheets, refs, internal):
    index = 1
    while index < len(source):
        m = REFERENCE.match(source, index)
        if m:
            require(m[1] is None or m[1] in sheets)
            points = [position(m[3], m[5])]
            if m[7]:
                points.append(position(m[7], m[9]))
                require(internal or ascending(*points))
            ref = Ref(m, m[1], points)
            refs.append(ref)
            yield "value", ref
        else:
            m = TOKEN.match(source, index)
            require(m)
            s = m[0]
            if s[0] == '"':
                yield "value", s[1:-1].replace('""', '"')
            elif s == "#REF!":
                yield "value", Error.REF
            elif s[0].isdigit() or s[0] == ".":
                n = float(s) if "." in s else int(s)
                require(type(n) is int or math.isfinite(n))
                yield "value", n
            elif s.isalpha():
                name = s.upper()
                require(name in AGG or name in ("IF", "IFERROR"))
                yield "function", name
            elif not s.isspace():
                yield "operator", s
        index = m.end()


def is_range(node):
    return isinstance(node, Ref) and len(node.points) == 2


def parse(source, sheets, internal=False):
    # Shunting yard. Each open parenthesis records its value-stack base
    # and number of completed arguments. Prefix operators never pop power.
    values, ops, refs = [], [], []
    need_value = True
    function = None

    def reduce_op():
        op = ops.pop()
        right = values.pop()
        require(not is_range(right))
        if op in ("u+", "u-"):
            values.append((op, right))
        else:
            left = values.pop()
            require(not is_range(left))
            values.append((op, left, right))

    for kind, item in tokens(source, sheets, refs, internal):
        if function:
            require(kind == "operator" and item == "(")
        if kind == "value":
            require(need_value)
            values.append(item)
            need_value = False
        elif kind == "function":
            require(need_value)
            function = item
        elif item == "(":
            require(need_value)
            ops.append([function, len(values), 0])
            function = None
        elif item in (",", ")"):
            require(not need_value)
            while ops and isinstance(ops[-1], str):
                reduce_op()
            require(ops)
            name, base, commas = ops[-1]
            require(len(values) == base + commas + 1)
            if item == ",":
                require(name)
                ops[-1][2] += 1
                need_value = True
            else:
                ops.pop()
                if name:
                    args = values[base:]
                    if name not in AGG:
                        require(len(args) == (3 if name == "IF" else 2))
                        require(not any(map(is_range, args)))
                    values[base:] = [(name, *args)]
        elif need_value:
            require(item in ("+", "-"))
            ops.append("u" + item)
        else:
            while ops and isinstance(ops[-1], str):
                top = ops[-1]
                if PRIORITY[top] < PRIORITY[item] or top == item == "^":
                    break
                reduce_op()
            ops.append(item)
            need_value = True
    require(not need_value)
    while ops:
        require(isinstance(ops[-1], str))
        reduce_op()
    require(len(values) == 1 and not is_range(values[0]))
    return Formula(source, values[0], refs)
