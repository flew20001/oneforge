"""GridShift JSON-lines service. All history and data are process-local."""
from collections import deque
from dataclasses import dataclass
import json
import math
import re
import sys

from formulas import Formula, LIMITS, address, require
from calculation import calculate


def valid_name(name):
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z]+", name))


def compile_value(raw, sheets):
    if isinstance(raw, str):
        return Formula(raw, sheets) if raw.startswith("=") else raw
    require(raw is None or type(raw) is int or
            (type(raw) is float and math.isfinite(raw)))
    return raw


@dataclass
class Change:
    """Patch a cell dictionary for local edits, or sheet bindings for global ones."""
    target: dict
    before: dict
    after: dict

    def apply(self, forward):
        for key, value in (self.after if forward else self.before).items():
            if value is None:
                self.target.pop(key, None)
            else:
                self.target[key] = value


class Workbook:
    def __init__(self):
        self.sheets = {}
        self.past = deque(maxlen=128)
        self.future = []

    def commit(self, target, writes):
        before = {k: target.get(k) for k in writes}
        change = Change(target, before, writes)
        change.apply(True)
        self.past.append(change)
        self.future.clear()
        return True

    def request(self, command):
        require(type(command) is list)
        match command:
            case ["undo"] | ["redo"]:
                forward = command[0] == "redo"
                source, dest = ((self.future, self.past) if forward else
                                (self.past, self.future))
                if not source:
                    return False
                change = source.pop()
                change.apply(forward)
                dest.append(change)
                return True
            case ["sheet", name]:
                valid_name(name)
                require(name not in self.sheets)
                return self.commit(self.sheets, {name: {}})
            case [("raw" | "get") as op, str() as name, loc]:
                key = address(loc)
                if op == "get":
                    return calculate(self.sheets, name, key)
                cell = self.sheets[name].get(key)
                return cell.source if isinstance(cell, Formula) else cell
            case ["set", str() as name, loc, value]:
                return self.commit(self.sheets[name], {
                    address(loc): compile_value(value, self.sheets)})
            case ["batch", str() as name, dict() as values]:
                return self.commit(self.sheets[name], {
                    address(loc): compile_value(value, self.sheets)
                    for loc, value in values.items()})
            case ["copy", str() as name, first, last, str() as dest, start]:
                return self.copy(self.sheets[name], address(first), address(last),
                                 self.sheets[dest], address(start))
            case ["rename", str() as name, new]:
                valid_name(new)
                require(name in self.sheets and new not in self.sheets)
                return self.rebuild(name, new)
            case [("insert" | "delete") as op, str() as name,
                  ("row" | "col") as axis, pos, count]:
                dim = int(axis == "col")
                require(name in self.sheets and type(pos) is type(count) is int)
                require(pos > 0 and count > 0 and pos + count - 1 <= LIMITS[dim])
                return self.rebuild(name, name, (dim, pos, count, op == "insert"))
            case _:
                return False

    def copy(self, source, first, last, target, start):
        r, c = first
        nr, nc = last[0] - r, last[1] - c
        a, b = start
        require(nr >= 0 and nc >= 0 and a + nr <= LIMITS[0] and b + nc <= LIMITS[1])
        offset = a - r, b - c
        # Small copies probe directly. Large copies operate on occupied cells,
        # including destinations that need to be cleared. Neither path mutates
        # target until all source formulas have been translated.
        def translate(value):
            if isinstance(value, Formula):
                return value.rewrite(self.sheets, offset=offset)
            return value

        if (nr + 1) * (nc + 1) <= len(source) + len(target):
            writes = {(a + i, b + j): translate(source.get((r + i, c + j)))
                      for i in range(nr + 1) for j in range(nc + 1)}
            return self.commit(target, writes)

        writes = {(i, j): None for i, j in target
                  if a <= i <= a + nr and b <= j <= b + nc}
        for (i, j), value in source.items():
            if r <= i <= last[0] and c <= j <= last[1]:
                writes[i + offset[0], j + offset[1]] = translate(value)
        return self.commit(target, writes)

    def rebuild(self, name, new, edit=None):
        # Stage complete replacement dictionaries. Older patches retain their
        # original dictionary identities, which undo restores in LIFO order.
        names = (self.sheets.keys() - {name}) | {new}
        writes = {name: None}
        for owner, cells in self.sheets.items():
            updated = {}
            for key, value in cells.items():
                if owner == name and edit:
                    dim, pos, count, inserting = edit
                    x = key[dim]
                    if not inserting and pos <= x < pos + count:
                        continue
                    if x >= pos:
                        x += count if inserting else -count
                        require(x <= LIMITS[dim])
                        key = (key[0], x) if dim else (x, key[1])
                if isinstance(value, Formula):
                    value = value.rewrite(names, owner=owner, target=name,
                                          replacement=new, edit=edit)
                updated[key] = value
            writes[new if owner == name else owner] = updated
        return self.commit(self.sheets, writes)


def main():
    book = Workbook()
    for line in sys.stdin.buffer:
        try:
            result = book.request(json.loads(line.decode("utf-8")))
            reply = json.dumps(result, allow_nan=False)
        except (ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
            reply = "false"
        print(reply, flush=True)


if __name__ == "__main__":
    main()
