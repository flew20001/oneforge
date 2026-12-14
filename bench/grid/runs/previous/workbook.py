"""Sparse sheets, local change sets and reversible structural operations."""
import math
import re
from collections import deque
from dataclasses import dataclass

from evaluator import Evaluation, populated
from formula import LIMITS, Formula, address, ascending, parse, require, valid


@dataclass(slots=True)
class Edit:
    # Local writes retain only changed addresses. Structural edits exchange
    # complete sheet maps. Undo always unwinds later writes before an exchange.
    sheet: str | None
    before: dict
    after: dict

    def apply(self, book, forward):
        values = self.after if forward else self.before
        if self.sheet is None:
            book.sheets = values
        else:
            cells = book.sheets[self.sheet]
            for pos, value in values.items():
                if value is None:
                    cells.pop(pos, None)
                else:
                    cells[pos] = value
        # Reads between edits share results. Rebuild on demand after every
        # mutation, including undo/redo, so lazy dependencies cannot go stale.
        book.reads = Evaluation(book.sheets)


class Workbook:
    def __init__(self):
        self.sheets = {}
        self.reads = Evaluation(self.sheets)
        self.past = deque(maxlen=64)
        self.future = []

    def existing(self, name):
        require(isinstance(name, str) and name in self.sheets)
        return self.sheets[name]

    def fresh(self, name):
        require(isinstance(name, str) and re.fullmatch("[A-Za-z]+", name))
        require(name not in self.sheets)

    def prepare(self, value):
        if isinstance(value, str) and value.startswith("="):
            return parse(value, self.sheets)
        require(value is None or type(value) in (str, int)
                or type(value) is float and math.isfinite(value))
        return value

    def write(self, name, changes):
        cells = self.existing(name)
        return Edit(name, {p: cells.get(p) for p in changes}, changes)

    def copy(self, name, first, last, dest, anchor):
        source = self.existing(name)
        target = self.existing(dest)
        a, b, d = map(address, (first, last, anchor))
        require(ascending(a, b))
        offset = d[0] - a[0], d[1] - a[1]

        def move(p):
            return p[0] + offset[0], p[1] + offset[1]

        end = move(b)
        require(valid(end))
        changes = {p: None for p in populated(target, (d, end))}
        for p in populated(source, (a, b)):
            value = source[p]
            if isinstance(value, Formula):
                value = value.rewrite(self.sheets, lambda r: r.replacements(r.shifted(offset)))
            changes[move(p)] = value
        return self.write(dest, changes)

    def rename(self, old, new):
        self.existing(old)
        self.fresh(new)
        after = {new if s == old else s: {} for s in self.sheets}

        def rename_ref(ref):
            if ref.sheet == old:
                yield *ref.match.span(1), new

        for name, cells in self.sheets.items():
            target = after[new if name == old else name]
            for p, value in cells.items():
                if isinstance(value, Formula):
                    value = value.rewrite(after, rename_ref)
                target[p] = value
        return Edit(None, self.sheets, after)

    def resize(self, name, axis, start, count, inserting):
        self.existing(name)
        require(axis in ("col", "row"))
        i = int(axis == "row")
        require(type(start) is int and type(count) is int and count > 0)
        require(1 <= start <= start + count - 1 <= LIMITS[i])
        delta = count if inserting else -count
        after = {s: {} for s in self.sheets}

        def transform(ref):
            if (ref.sheet or owner) == name:
                yield from ref.replacements(ref.resized(i, start, delta))

        for owner, cells in self.sheets.items():
            for p, value in cells.items():
                if owner == name and p[i] >= start:
                    if not inserting and p[i] < start + count:
                        continue
                    dest = list(p)
                    dest[i] += delta
                    require(valid(dest))
                    p = tuple(dest)
                if isinstance(value, Formula):
                    value = value.rewrite(after, transform)
                after[owner][p] = value
        return Edit(None, self.sheets, after)

    def execute(self, command):
        match command:
            case ["undo"] | ["redo"]:
                forward = command[0] == "redo"
                src, dst = (self.future, self.past) if forward else (self.past, self.future)
                if not src:
                    return False
                edit = src.pop()
                edit.apply(self, forward)
                dst.append(edit)
                return True
            case ["get" | "raw" as op, name, pos]:
                cells = self.existing(name)
                point = address(pos)
                if op == "get":
                    return self.reads.get(name, point)
                value = cells.get(point)
                return value.source if isinstance(value, Formula) else value
            case ["sheet", name]:
                self.fresh(name)
                edit = Edit(None, self.sheets, self.sheets | {name: {}})
            case ["set", name, pos, value]:
                edit = self.write(name, {address(pos): self.prepare(value)})
            case ["batch", name, dict() as values]:
                edit = self.write(name, {address(p): self.prepare(v) for p, v in values.items()})
            case ["copy", name, first, last, dest, anchor]:
                edit = self.copy(name, first, last, dest, anchor)
            case ["rename", old, new]:
                edit = self.rename(old, new)
            case ["insert" | "delete" as op, name, axis, start, count]:
                edit = self.resize(name, axis, start, count, op == "insert")
            case _:
                return False
        edit.apply(self, True)
        self.past.append(edit)
        self.future.clear()
        return True
