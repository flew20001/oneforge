"""Iterative demand-driven evaluation with a fresh memo table for each read."""
from enum import Enum
import math
import operator

from formulas import Formula


class Error(Enum):
    REF = "#REF!"
    VALUE = "#VALUE!"
    DIV = "#DIV/0!"


def numeric(value):
    if value is None:
        return 0
    if type(value) is bool:
        return int(value)
    if isinstance(value, str):
        return Error.VALUE
    return value


def display(value):
    if value is None:
        return ""
    if type(value) is bool:
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


COMPARE = {"=": operator.eq, "<>": operator.ne, ">": operator.gt,
           "<": operator.lt, ">=": operator.ge, "<=": operator.le}
ARITHMETIC = {"+": operator.add, "-": operator.sub, "*": operator.mul,
              "/": operator.truediv, "^": operator.pow}


# Keep computed integers within Python 3.12's default JSON decimal limit.
MAX_INT_BITS = 14_280


def checked(value):
    if type(value) is int and value.bit_length() <= MAX_INT_BITS:
        return value
    if type(value) is float and math.isfinite(value):
        return value
    return Error.VALUE


def binary(op, left, right):
    if op in ARITHMETIC:
        left, right = numeric(left), numeric(right)
    if isinstance(left, Error):
        return left
    if isinstance(right, Error):
        return right
    if op == "&":
        return display(left) + display(right)
    if op in COMPARE:
        if left is None:
            left = "" if isinstance(right, str) else 0
        if right is None:
            right = "" if isinstance(left, str) else 0
        if isinstance(left, str) != isinstance(right, str):
            return Error.VALUE
        return COMPARE[op](left, right)
    try:
        if (op == "^" and type(left) is type(right) is int
                and right > 0 and (left.bit_length() - 1) * right >= MAX_INT_BITS):
            return Error.VALUE
        return checked(ARITHMETIC[op](left, right))
    except ZeroDivisionError:
        return Error.DIV
    except ArithmeticError:
        return Error.VALUE


def range_keys(cells, ref):
    a, b = (p.key for p in ref.points)
    r, s = sorted((a[0], b[0]))
    c, d = sorted((a[1], b[1]))
    if (s - r + 1) * (d - c + 1) <= max(32, len(cells)):
        for row in range(r, s + 1):
            for col in range(c, d + 1):
                if (row, col) in cells:
                    yield row, col
    else:
        yield from sorted((i, j) for i, j in cells if r <= i <= s and c <= j <= d)


def arguments(sheets, owner, args):
    for node in args:
        if node[0] == "range":
            ref = node[1]
            name = ref.sheet or owner
            for key in range_keys(sheets[name], ref):
                yield ("cell", name, key)
        else:
            yield ("expr", owner, node)


def aggregate(name, values):
    numbers = []
    for value in values:
        if isinstance(value, Error):
            return value
        if type(value) in (int, float):
            numbers.append(value)
    if name == "COUNT":
        return len(numbers)
    if not numbers:
        return Error.DIV if name == "AVERAGE" else 0
    if name == "MIN":
        return min(numbers)
    if name == "MAX":
        return max(numbers)
    try:
        total = sum(numbers)
        return checked(total if name == "SUM" else total / len(numbers))
    except ArithmeticError:
        return Error.VALUE


def calculate(sheets, name, key):
    # Work items replace recursive calls. Each expression leaves exactly one
    # value, and each active formula cell has a pending finish item.
    pending = [("cell", name, key)]
    active = set()
    memo = {}
    values = []
    while pending:
        task = pending.pop()
        match task:
            case ("cell", owner, loc):
                ident = owner, loc
                if ident in active:
                    # A path from the requested root is active. No surrounding
                    # computation, including IFERROR, can hide this result.
                    return "#CYCLE!"
                if ident in memo:
                    values.append(memo[ident])
                    continue
                cell = sheets[owner].get(loc)
                if isinstance(cell, Formula):
                    active.add(ident)
                    pending.append(("finish", ident))
                    pending.append(("expr", owner, cell.tree))
                else:
                    values.append(cell)
            case ("finish", ident):
                memo[ident] = values[-1]
                active.remove(ident)
            case ("expr", owner, node):
                match node:
                    case ("literal", value):
                        values.append(value)
                    case ("error",):
                        values.append(Error.REF)
                    case ("ref", ref):
                        pending.append(("cell", ref.sheet or owner, ref.points[0].key))
                    case ("unary", op, arg):
                        pending.append(("sign", op))
                        pending.append(("expr", owner, arg))
                    case ("binary", op, left, right):
                        pending.append(("combine", op))
                        pending.append(("expr", owner, right))
                        pending.append(("expr", owner, left))
                    case ("call", ("IF" | "IFERROR") as fun, args):
                        pending.append(("branch", owner, fun, args))
                        pending.append(("expr", owner, args[0]))
                    case ("call", fun, args):
                        pending.append(("fold", fun, len(values),
                                        arguments(sheets, owner, args)))
            case ("sign", op):
                value = numeric(values.pop())
                values.append(value if op == "+" or isinstance(value, Error) else -value)
            case ("combine", op):
                right, left = values.pop(), values.pop()
                values.append(binary(op, left, right))
            case ("branch", owner, fun, args):
                condition = values[-1]
                if fun == "IFERROR":
                    if not isinstance(condition, Error):
                        continue
                    index = 1
                else:
                    if isinstance(condition, Error):
                        continue
                    index = 1 if condition else 2
                values.pop()
                pending.append(("expr", owner, args[index]))
            case ("fold", fun, start, iterator):
                arg = next(iterator, None)
                if arg is None:
                    values[start:] = [aggregate(fun, values[start:])]
                else:
                    pending.append(task)
                    pending.append(arg)
    result = values.pop()
    return result.value if isinstance(result, Error) else result
