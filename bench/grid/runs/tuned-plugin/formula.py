"""GridShift formula grammar, preserving source offsets for structural edits."""
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
import math
import operator
import re

ROWS, COLS = 1_000_000, 18_278
AGGREGATES = {"SUM", "MAX", "MIN", "COUNT", "AVERAGE"}
ARITY = {"IF": 3, "IFERROR": 2}
COMPARE = {"=": operator.eq, "<>": operator.ne, "<": operator.lt,
           "<=": operator.le, ">": operator.gt, ">=": operator.ge}
PRECEDENCE = {**dict.fromkeys(COMPARE, 1), "&": 2, "+": 3, "-": 3,
              "*": 4, "/": 4, "u+": 5, "u-": 5, "^": 6}


class Error(Enum):
    REF = "#REF!"
    DIV = "#DIV/0!"
    VALUE = "#VALUE!"
    CYCLE = "#CYCLE!"


def require(ok):
    if not ok:
        raise ValueError("invalid input")


def column_name(number):
    result = ""
    while number:
        number, rem = divmod(number - 1, 26)
        result = chr(65 + rem) + result
    return result


ADDRESS = re.compile(r"(\$?)([A-Z]{1,3})(\$?)([1-9][0-9]{0,6})")


@dataclass(frozen=True, slots=True)
class Point:
    row: int
    col: int
    fixed_row: bool
    fixed_col: bool
    span: tuple

    def render(self, row, col):
        return ("$" if self.fixed_col else "") + column_name(col) + (
            "$" if self.fixed_row else "") + str(row)

    def offset(self, dr, dc):
        return self.row + (0 if self.fixed_row else dr), self.col + (0 if self.fixed_col else dc)


def point(token, span):
    match = ADDRESS.fullmatch(token)
    require(match)
    ac, letters, ar, digits = match.groups()
    col = 0
    for char in letters:
        col = col * 26 + ord(char) - 64
    row = int(digits)
    require(row <= ROWS)
    return Point(row, col, bool(ar), bool(ac), span)


def address(token):
    require(isinstance(token, str) and "$" not in token)
    p = point(token, None)
    return p.row, p.col


@dataclass(frozen=True, slots=True)
class Reference:
    sheet: str | None
    first: Point
    last: Point | None
    span: tuple

    def bounds(self):
        a, b = self.first, self.last or self.first
        return a.row, a.col, b.row, b.col


@dataclass(slots=True)
class Expression:
    op: str
    args: tuple


_POINT = r"\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}"
TOKEN = re.compile(
    r'(?P<string>"(?:[^"]|"")*")|(?P<error>\#REF!)|'
    rf'(?P<ref>(?:(?P<sheet>[a-zA-Z]+)\s*!\s*)?(?P<a>{_POINT})(?:\s*:\s*(?P<b>{_POINT}))?)|'
    r'(?P<number>(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)|'
    r'(?P<function>[a-zA-Z]+)\s*\(|(?P<operator><>|>=|<=|[()^&+*/=,<>-])|(?P<space>\s+)'
)


def is_range(arg):
    return isinstance(arg, Reference) and arg.last is not None


@lru_cache(maxsize=65536)
def compile_formula(source):
    """Shunting yard. Function frames track the base of their arguments."""
    refs, operands, operators, frames = [], [], [], []
    expect_value = True
    pos = 1

    def reduce_operator():
        op = operators.pop()
        n = 1 if op.startswith("u") else 2
        args = tuple(operands[-n:])
        require(len(args) == n and not any(map(is_range, args)))
        operands[-n:] = [Expression(op, args)]

    while pos < len(source):
        match = TOKEN.match(source, pos)
        require(match)
        pos = match.end()
        kind = match.lastgroup
        token = match.group(kind)
        if kind == "space":
            continue
        if kind == "function" or token == "(":
            require(expect_value)
            name = token.upper() if kind == "function" else None
            require(name is None or name in AGGREGATES or name in ARITY)
            frames.append((name, len(operands)))
            operators.append("(")
        elif token in (")", ","):
            require(frames and not expect_value)
            while operators[-1] != "(":
                reduce_operator()
            name, base = frames[-1]
            if token == ",":
                require(name)
                expect_value = True
                continue
            frames.pop()
            operators.pop()
            if name:
                args = tuple(operands[base:])
                if name in ARITY:
                    require(len(args) == ARITY[name] and not any(map(is_range, args)))
                operands[base:] = [Expression(name, args)]
        elif kind == "operator":
            if expect_value:
                require(token in ("+", "-"))
                operators.append("u" + token)
                continue
            while operators and operators[-1] != "(":
                prev = PRECEDENCE[operators[-1]]
                if prev < PRECEDENCE[token] or (prev == PRECEDENCE[token] and token == "^"):
                    break
                reduce_operator()
            operators.append(token)
            expect_value = True
        else:
            require(expect_value)
            if kind == "ref":
                a = point(match["a"], match.span("a"))
                b = point(match["b"], match.span("b")) if match["b"] else None
                require(not b or (a.row <= b.row and a.col <= b.col))
                value = Reference(match["sheet"], a, b, match.span())
                refs.append(value)
            elif kind == "error":
                value = Error.REF
            elif kind == "string":
                value = token[1:-1].replace('""', '"')
            else:
                value = int(token) if token.isdigit() else float(token)
                require(math.isfinite(value))
            operands.append(value)
            expect_value = False
    require(not expect_value and not frames)
    while operators:
        reduce_operator()
    require(len(operands) == 1 and not is_range(operands[0]))
    return operands[0], tuple(refs)


def displaced(low, high, start, count, deleting):
    """Return the surviving interval, closing any gap left by a deletion."""
    if high < start:
        return low, high
    if not deleting:
        return low + (count if start <= low else 0), high + count
    stop = start + count
    if low >= stop:
        return low - count, high - count
    if low >= start and high < stop:
        return None
    return min(low, start), high - count if high >= stop else start - 1


def rewrite(raw, own_sheet, *, offset=None, target=None, rename=None, shift=None):
    """Apply edits only to parsed spans. Exactly one edit mode is supplied."""
    if not isinstance(raw, str) or not raw.startswith("="):
        return raw
    changes = []
    for ref in compile_formula(raw)[1]:
        if target and (ref.sheet or own_sheet) != target:
            continue
        if rename:
            if ref.sheet:
                start = ref.span[0]
                changes.append((start, start + len(ref.sheet), rename))
            continue
        points = (ref.first, ref.last) if ref.last else (ref.first,)
        if offset:
            coords = [p.offset(*offset) for p in points]
        else:
            axis, start, count, deleting = shift
            idx = int(axis == "col")
            coords = [[p.row, p.col] for p in points]
            interval = displaced(coords[0][idx], coords[-1][idx], start, count, deleting)
            if interval is None:
                changes.append((*ref.span, Error.REF.value))
                continue
            coords[0][idx], coords[-1][idx] = interval
        if any(not (1 <= r <= ROWS and 1 <= c <= COLS) for r, c in coords):
            changes.append((*ref.span, Error.REF.value))
            continue
        if len(coords) == 2 and any(x > y for x, y in zip(*coords)):
            changes.append((*ref.span, Error.REF.value))
            continue
        for p, (r, c) in zip(points, coords):
            if (r, c) != (p.row, p.col):
                changes.append((*p.span, p.render(r, c)))
    parts, pos = [], 0
    for start, end, replacement in changes:
        parts.extend([raw[pos:start], replacement])
        pos = end
    parts.append(raw[pos:])
    return "".join(parts)


def display(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def finite(value):
    if isinstance(value, complex) or not math.isfinite(value):
        return Error.VALUE
    return value


def aggregate(op, nums, total=None):
    """Reduce ordered numbers, optionally reusing an exact integer sum."""
    if op == "COUNT":
        return len(nums)
    if not nums:
        return Error.DIV if op == "AVERAGE" else 0
    try:
        if op in ("SUM", "AVERAGE"):
            if total is None:
                total = sum(nums)
            return finite(total / len(nums) if op == "AVERAGE" else total)
        return finite((min if op == "MIN" else max)(nums))
    except OverflowError:
        return Error.VALUE


def calculate(op, args):
    """Eager operations. Cycles are not catchable, even behind earlier errors."""
    if Error.CYCLE in args:
        return Error.CYCLE
    for value in args:
        if isinstance(value, Error):
            return value
    try:
        if op in AGGREGATES:
            nums = [x for x in args if type(x) in (int, float)]
            return aggregate(op, nums)
        if op == "&":
            return display(args[0]) + display(args[1])
        if op in COMPARE:
            a, b = args
            if a is None:
                a = "" if isinstance(b, str) else 0
            if b is None:
                b = "" if isinstance(a, str) else 0
            if isinstance(a, str) != isinstance(b, str):
                return Error.VALUE
            return COMPARE[op](a, b)
        if any(isinstance(x, str) for x in args):
            return Error.VALUE
        a = args[0] or 0
        if op == "u+":
            return +a
        if op == "u-":
            return -a
        b = args[1] or 0
        if op == "^":
            # Limit integer power work for arbitrary user-supplied exponents.
            if type(a) is int and type(b) is int and 0 <= b <= 1024:
                if abs(a) > 1 and (abs(a).bit_length() - 1) * b > 1024:
                    return Error.VALUE
                return finite(a ** b)
            return finite(float(a) ** b)
        return finite({"+": operator.add, "-": operator.sub, "*": operator.mul,
                       "/": operator.truediv}[op](a, b))
    except ZeroDivisionError:
        return Error.DIV
    except (OverflowError, ValueError):
        return Error.VALUE


def evaluate(root, sheet, range_keys, literal_range=None):
    """Yield requested cell keys. Neither AST nor cell traversal uses recursion."""
    pending = [(root, None)]
    values = []
    while pending:
        node, base = pending.pop()
        if isinstance(node, Reference):
            target = node.sheet or sheet
            if node.last:
                for key in range_keys(target, node.bounds()):
                    values.append((yield key))
            else:
                values.append((yield (target, node.first.row, node.first.col)))
        elif not isinstance(node, Expression):
            values.append(node)
        elif base is None:
            if (literal_range and node.op in AGGREGATES and len(node.args) == 1
                    and is_range(node.args[0])):
                ref = node.args[0]
                data = literal_range(ref.sheet or sheet, ref.bounds())
                if data is not None:
                    values.append(aggregate(node.op, data.numbers, data.total))
                    continue
            pending.append((node, len(values)))
            if node.op in ARITY:
                pending.append((node.args[0], None))
            else:
                pending.extend((arg, None) for arg in reversed(node.args))
        elif node.op == "IF":
            condition = values[-1]
            if not isinstance(condition, Error):
                values.pop()
                pending.append((node.args[1 if condition else 2], None))
        elif node.op == "IFERROR":
            if isinstance(values[-1], Error) and values[-1] != Error.CYCLE:
                values.pop()
                pending.append((node.args[1], None))
        else:
            result = calculate(node.op, values[base:])
            del values[base:]
            values.append(result)
    return values[0]
