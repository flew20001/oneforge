"""Safe expression grammar and source-preserving reference transformations."""
from dataclasses import dataclass
import math
import re

LIMITS = (1_000_000, 18_278)
CELL = re.compile(r"(\$?)([A-Z]{1,3})(\$?)([1-9][0-9]{0,6})")
TOKEN = re.compile(
    r'\s+|"(?:[^"]|"")*"|#REF!|\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}|'
    r'[A-Za-z]+|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|'
    r'<>|>=|<=|[-+*/^&=<>()!,.:]'
)
PRIORITY = {"=": 1, "<>": 1, "<": 1, ">": 1, "<=": 1, ">=": 1,
            "&": 2, "+": 3, "-": 3, "*": 4, "/": 4, "^": 6}
AGGREGATES = {"SUM", "COUNT", "MIN", "MAX", "AVERAGE"}


def require(ok):
    if not ok:
        raise ValueError("invalid input")


def coordinates(match):
    col = 0
    for letter in match[2]:
        col = col * 26 + ord(letter) - 64
    row = int(match[4])
    require(row <= LIMITS[0])
    return row, col


def address(text):
    require(isinstance(text, str) and "$" not in text)
    match = CELL.fullmatch(text)
    require(match)
    return coordinates(match)


def column(n):
    result = ""
    while n:
        n, remainder = divmod(n - 1, 26)
        result = chr(65 + remainder) + result
    return result


@dataclass(frozen=True, slots=True)
class Endpoint:
    start: int
    end: int
    key: tuple
    absolute: tuple

    def render(self, key):
        row, col = key
        return ("$" * self.absolute[1] + column(col) +
                "$" * self.absolute[0] + str(row))


def shifted_bounds(lo, hi, pos, count, inserting):
    if inserting:
        return lo + (count if pos <= lo else 0), hi + (count if pos <= hi else 0)
    end = pos + count
    if hi < pos:
        return lo, hi
    if lo >= end:
        return lo - count, hi - count
    if lo >= pos and hi < end:
        return None
    return min(lo, pos), max(pos - 1, hi - count)


@dataclass(frozen=True, slots=True)
class Reference:
    start: int
    sheet: str | None
    points: tuple

    def move(self, offset, edit):
        coords = [list(p.key) for p in self.points]
        if offset is not None:
            for coord, point in zip(coords, self.points):
                for dim in (0, 1):
                    if not point.absolute[dim]:
                        coord[dim] += offset[dim]
        else:
            dim, pos, count, inserting = edit
            x, y = coords[0][dim], coords[-1][dim]
            bounds = shifted_bounds(min(x, y), max(x, y), pos, count, inserting)
            if bounds is None:
                return None
            coords[0][dim], coords[-1][dim] = bounds if x <= y else bounds[::-1]
        for row, col in coords:
            if not (1 <= row <= LIMITS[0] and 1 <= col <= LIMITS[1]):
                return None
        return coords


class Formula:
    __slots__ = ("source", "tree", "references")

    def __init__(self, source, names, rewritten=False):
        self.source = source
        parser = Parser(source, names, rewritten)
        self.tree = parser.expression()
        require(parser.token == "")
        self.references = parser.references

    def rewrite(self, names, *, offset=None, owner=None, target=None,
                replacement=None, edit=None):
        patches = []
        for ref in self.references:
            if offset is None:
                if (ref.sheet or owner) != target:
                    continue
                if edit is None:
                    if ref.sheet is not None:
                        patches.append((ref.start, ref.start + len(target), replacement))
                    continue
            moved = ref.move(offset, edit)
            if moved is None:
                patches.append((ref.start, ref.points[-1].end, "#REF!"))
            else:
                for point, key in zip(ref.points, moved):
                    if point.key != tuple(key):
                        patches.append((point.start, point.end, point.render(key)))
        if not patches:
            return self
        parts = []
        last = 0
        for start, end, text in patches:
            parts.extend((self.source[last:start], text))
            last = end
        parts.append(self.source[last:])
        return Formula("".join(parts), names, rewritten=True)


class Parser:
    def __init__(self, source, names, rewritten):
        self.source = source
        self.names = names
        self.rewritten = rewritten
        self.references = []
        self.end = 1
        self.token = ""
        self.take()

    def take(self, expected=None):
        previous = self.token
        require(expected is None or expected == previous)
        while self.end < len(self.source):
            self.start = self.end
            match = TOKEN.match(self.source, self.start)
            require(match)
            self.token = match[0]
            self.end = match.end()
            if not self.token.isspace():
                return previous
        self.token = ""
        return previous

    def point(self):
        match = CELL.fullmatch(self.token)
        require(match)
        result = Endpoint(self.start, self.end, coordinates(match),
                          (bool(match[3]), bool(match[1])))
        self.take()
        return result

    def reference(self, start, sheet, range_allowed):
        first = self.point()
        points = (first,)
        if self.token == ":":
            require(range_allowed)
            self.take()
            last = self.point()
            # Mixed absolute references can cross during copy. Retain the
            # original endpoint order even for such generated ranges.
            require(self.rewritten or all(a <= b for a, b in zip(first.key, last.key)))
            points += (last,)
        ref = Reference(start, sheet, points)
        self.references.append(ref)
        return ("range" if len(points) == 2 else "ref", ref)

    def expression(self, minimum=1, range_allowed=False):
        token = self.token
        require(token)
        if token in ("+", "-"):
            self.take()
            left = ("unary", token, self.expression(5))
        elif token == "(":
            self.take()
            left = self.expression(range_allowed=range_allowed)
            self.take(")")
        elif token.startswith('"'):
            left = ("literal", self.take()[1:-1].replace('""', '"'))
        elif token == "#REF!":
            self.take()
            left = ("error",)
        elif CELL.fullmatch(token):
            left = self.reference(self.start, None, range_allowed)
        elif token.isalpha():
            start = self.start
            self.take()
            if self.token == "!":
                require(token in self.names)
                self.take()
                left = self.reference(start, token, range_allowed)
            else:
                left = self.function(token.upper())
        else:
            require(token[0].isdigit() or token.startswith("."))
            number = self.take()
            value = int(number) if number.isdigit() else float(number)
            require(type(value) is int or math.isfinite(value))
            left = ("literal", value)

        while PRIORITY.get(self.token, 0) >= minimum:
            require(left[0] != "range")
            op = self.take()
            right = self.expression(PRIORITY[op] + (op != "^"))
            left = ("binary", op, left, right)
        return left

    def function(self, name):
        aggregate = name in AGGREGATES
        require(aggregate or name in ("IF", "IFERROR"))
        self.take("(")
        args = [self.expression(range_allowed=aggregate)]
        while self.token == ",":
            self.take()
            args.append(self.expression(range_allowed=aggregate))
        self.take(")")
        require(aggregate or len(args) == (3 if name == "IF" else 2))
        return ("call", name, args)
