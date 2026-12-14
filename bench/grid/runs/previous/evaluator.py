"""Demand-driven graph evaluation. Results last until the next edit."""
import math
import operator
from formula import AGG, Error, Formula, Ref, is_range

COMPARE = {"=": operator.eq, "<>": operator.ne, "<": operator.lt,
           ">": operator.gt, "<=": operator.le, ">=": operator.ge}
ARITH = {"+": operator.add, "-": operator.sub, "*": operator.mul,
         "/": operator.truediv, "^": operator.pow}


def text(value):
    if value is None:
        return ""
    if type(value) is float and value.is_integer():
        return str(int(value))
    if type(value) is bool:
        return str(value).upper()
    return str(value)


def safe_number(n):
    if type(n) is int:
        return n if n.bit_length() <= 14280 else Error.VALUE
    return n if type(n) is float and math.isfinite(n) else Error.VALUE


def binary(op, a, b):
    if Error.CYCLE in (a, b):
        return Error.CYCLE
    if isinstance(a, Error):
        return a
    if isinstance(b, Error):
        return b
    if op == "&":
        return text(a) + text(b)
    if a is None:
        a = "" if op in COMPARE and isinstance(b, str) else 0
    if b is None:
        b = "" if op in COMPARE and isinstance(a, str) else 0
    if op in COMPARE:
        if isinstance(a, str) != isinstance(b, str):
            return Error.VALUE
        return COMPARE[op](a, b)
    if isinstance(a, str) or isinstance(b, str):
        return Error.VALUE
    if op == "^" and type(a) is int and type(b) is int and abs(a) > 1:
        if (abs(a).bit_length() - 1) * b > 14280:
            return Error.VALUE
    try:
        return safe_number(ARITH[op](a, b))
    except ZeroDivisionError:
        return Error.DIV
    except ArithmeticError:
        return Error.VALUE


def populated(cells, points):
    (c, r), (d, s) = points
    c, d = sorted((c, d))
    r, s = sorted((r, s))
    if (d-c+1)*(s-r+1) <= len(cells):
        for row in range(r, s+1):
            for col in range(c, d+1):
                if (col, row) in cells:
                    yield col, row
    else:
        yield from sorted((p for p in cells if c <= p[0] <= d and r <= p[1] <= s),
                          key=lambda p: (p[1], p[0]))


class Evaluation:
    def __init__(self, sheets):
        self.sheets = sheets
        self.cache = {}
        self.active = set()

    def get(self, sheet, point):
        # Drive suspended computations explicitly, including lazy branches.
        stack = [self.cell(sheet, point)]
        value = None
        while stack:
            try:
                child = stack[-1].send(value)
                stack.append(child)
                value = None
            except StopIteration as finished:
                stack.pop()
                value = finished.value
        return value.value if isinstance(value, Error) else value

    def cell(self, sheet, point):
        key = sheet, point
        if key in self.active:
            return Error.CYCLE
        if key in self.cache:
            return self.cache[key]
        value = self.sheets[sheet].get(point)
        if isinstance(value, Formula):
            self.active.add(key)
            value = yield self.expr(sheet, value.tree)
            self.active.remove(key)
            self.cache[key] = value
        return value

    def arguments(self, sheet, args):
        for arg in args:
            if is_range(arg):
                target = arg.sheet or sheet
                for point in populated(self.sheets[target], arg.points):
                    yield self.cell(target, point)
            else:
                yield self.expr(sheet, arg)

    def aggregate(self, sheet, op, args):
        count = 0
        result = 0
        error = None
        for request in self.arguments(sheet, args):
            value = yield request
            if value is Error.CYCLE:
                return value
            if isinstance(value, Error):
                error = error or value
            elif type(value) in (int, float) and not error:
                count += 1
                if op in ("SUM", "AVERAGE"):
                    result = binary("+", result, value)
                    if isinstance(result, Error):
                        error = result
                elif op in ("MIN", "MAX"):
                    choose = min if op == "MIN" else max
                    result = value if count == 1 else choose(result, value)
        if error:
            return error
        if op == "COUNT":
            return count
        if op == "AVERAGE":
            return binary("/", result, count)
        return result

    def expr(self, sheet, node):
        if isinstance(node, Ref):
            return (yield self.cell(node.sheet or sheet, node.points[0]))
        if not isinstance(node, tuple):
            return node
        op = node[0]
        if op in AGG:
            return (yield self.aggregate(sheet, op, node[1:]))
        a = yield self.expr(sheet, node[1])
        if a is Error.CYCLE:
            return a
        if op == "IFERROR":
            if isinstance(a, Error):
                return (yield self.expr(sheet, node[2]))
            return a
        if op == "IF":
            if isinstance(a, Error):
                return a
            return (yield self.expr(sheet, node[2] if a else node[3]))
        if op in ("u+", "u-"):
            return binary(op[1], 0, a)
        b = yield self.expr(sheet, node[2])
        return binary(op, a, b)
