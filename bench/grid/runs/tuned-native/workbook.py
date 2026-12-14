"""Sparse in-memory sheets, dependency tracking, and reversible mutations."""
from collections import deque
from dataclasses import dataclass
from functools import partial
import math
import re

from formula import (ROWS, COLS, Error, address, compile_formula, displaced,
                     evaluate, require, rewrite)


SMALL_RANGE = 256
MAX_RANGE_CELLS = 65_536
MAX_NUMERIC_RANGES = 16


def is_formula(value):
    return isinstance(value, str) and value.startswith("=")


def contains(rect, row, col):
    r1, c1, r2, c2 = rect
    return r1 <= row <= r2 and c1 <= col <= c2


def entries(sheet, rect):
    """Populated locations only, with cost bounded by the smaller search."""
    r1, c1, r2, c2 = rect
    if (r2 - r1 + 1) * (c2 - c1 + 1) <= len(sheet):
        for row in range(r1, r2 + 1):
            for col in range(c1, c2 + 1):
                if (row, col) in sheet:
                    yield row, col
    else:
        for pos in sheet:
            if contains(rect, *pos):
                yield pos


@dataclass(slots=True)
class Write:
    name: str
    before: dict
    after: dict

    def apply(self, book, forward):
        values = self.after if forward else self.before
        cells = book.sheets[self.name]
        book.invalidate(self.name, values)
        for pos, raw in values.items():
            if raw is None:
                cells.pop(pos, None)
            else:
                cells[pos] = raw


@dataclass(slots=True)
class ReplaceSheets:
    before: dict
    after: dict

    def apply(self, book, forward):
        # Structural edits form history boundaries. Intervening Writes are
        # replayed/reversed on the corresponding map in chronological order.
        book.sheets = self.after if forward else self.before
        book.reset_cache()


class Workbook:
    def __init__(self):
        self.sheets = {}
        self.past = deque(maxlen=64)
        self.future = []
        self.reset_cache()

    def reset_cache(self):
        self.cache = {}
        self.inputs = {}  # formula -> active cells, including blank references
        self.users = {}   # cell -> formulas using it
        self.regions = {}  # sheet -> {formula: large rectangles}
        self.numeric_ranges = {}  # (sheet, rect) -> row-major numeric literals

    def invalidate(self, name, changes):
        if len(changes) > 512:
            self.reset_cache()
            return
        # Update these even if formula results are already invalid. Several
        # writes (including undo and redo) can occur before the next read.
        for sheet, rect in list(self.numeric_ranges):
            if sheet != name:
                continue
            r1, c1, _, c2 = rect
            nums = self.numeric_ranges[sheet, rect]
            for (row, col), value in changes.items():
                if contains(rect, row, col):
                    if type(value) not in (int, float):
                        del self.numeric_ranges[sheet, rect]
                        break
                    nums[(row - r1) * (c2 - c1 + 1) + col - c1] = value
        if not self.cache:
            return
        pending = [(name, *pos) for pos in changes]
        for user, rects in self.regions.get(name, {}).items():
            if any(contains(rect, *pos) for pos in changes for rect in rects):
                pending.append(user)
        seen = set()
        while pending:
            key = pending.pop()
            if key in seen:
                continue
            seen.add(key)
            pending.extend(self.users.pop(key, ()))
            self.cache.pop(key, None)
            for source in self.inputs.pop(key, ()):
                users = self.users.get(source)
                if users is not None:
                    users.discard(key)
                    if not users:
                        del self.users[source]
            for watchers in self.regions.values():
                watchers.pop(key, None)

    def numeric_range(self, owner, name, rect):
        """Use one rectangle dependency for a dense block of literal numbers."""
        r1, c1, r2, c2 = rect
        size = (r2 - r1 + 1) * (c2 - c1 + 1)
        cells = self.sheets[name]
        if not SMALL_RANGE < size <= min(MAX_RANGE_CELLS, len(cells)):
            return None
        key = name, rect
        nums = self.numeric_ranges.get(key)
        if nums is None:
            nums = []
            for row in range(r1, r2 + 1):
                for col in range(c1, c2 + 1):
                    value = cells.get((row, col))
                    if type(value) not in (int, float):
                        return None
                    nums.append(value)
            if len(self.numeric_ranges) >= MAX_NUMERIC_RANGES:
                del self.numeric_ranges[next(iter(self.numeric_ranges))]
            self.numeric_ranges[key] = nums
        self.regions.setdefault(name, {}).setdefault(owner, set()).add(rect)
        return nums

    def range_keys(self, owner, name, rect):
        r1, c1, r2, c2 = rect
        if (r2 - r1 + 1) * (c2 - c1 + 1) <= SMALL_RANGE:
            for row in range(r1, r2 + 1):
                for col in range(c1, c2 + 1):
                    yield name, row, col
        else:
            # Skipping absent cells needs an extra watcher so inserting a value
            # anywhere in the rectangle also invalidates this aggregate.
            self.regions.setdefault(name, {}).setdefault(owner, set()).add(rect)
            for row, col in sorted(entries(self.sheets[name], rect)):
                yield name, row, col

    def value(self, key):
        stack = []
        active = set()
        while True:
            if key in active:
                result = Error.CYCLE
            elif key in self.cache:
                result = self.cache[key]
            else:
                name, row, col = key
                result = self.sheets[name].get((row, col))
                if is_formula(result):
                    expr, _ = compile_formula(result)
                    active.add(key)
                    program = evaluate(expr, name, partial(self.range_keys, key),
                                       partial(self.numeric_range, key))
                    stack.append((key, program))
                    result = None
            if result is Error.CYCLE:
                # Every suspended formula is an active dependent. No operator
                # can mask a cycle, so avoid walking sibling subgraphs. The
                # edges already recorded suffice to invalidate this path.
                for owner, _ in stack:
                    self.cache[owner] = Error.CYCLE
                return Error.CYCLE.value
            # Drive the suspended parent until it needs another value, or
            # finishes and passes its result back up the explicit call stack.
            while stack:
                owner, program = stack[-1]
                try:
                    key = program.send(result)
                except StopIteration as done:
                    stack.pop()
                    active.remove(owner)
                    result = self.cache[owner] = done.value
                else:
                    self.inputs.setdefault(owner, set()).add(key)
                    self.users.setdefault(key, set()).add(owner)
                    break
            else:
                return result.value if isinstance(result, Error) else result

    def commit(self, change):
        change.apply(self, True)
        self.past.append(change)
        self.future.clear()
        return True

    def write(self, name, changes):
        sheet = self.sheets[name]
        for raw in changes.values():
            if is_formula(raw):
                _, refs = compile_formula(raw)
                require(all(not r.sheet or r.sheet in self.sheets for r in refs))
            elif raw is not None and not isinstance(raw, str):
                require(type(raw) in (int, float) and math.isfinite(raw))
        return self.commit(Write(name, {p: sheet.get(p) for p in changes}, changes))

    def copy(self, source, first, last, dest, anchor):
        src, dst = self.sheets[source], self.sheets[dest]
        r1, c1 = address(first)
        r2, c2 = address(last)
        r, c = address(anchor)
        dr, dc = r - r1, c - c1
        require(r1 <= r2 and c1 <= c2 and r2 + dr <= ROWS and c2 + dc <= COLS)
        changes = dict.fromkeys(entries(dst, (r, c, r2 + dr, c2 + dc)))
        for row, col in entries(src, (r1, c1, r2, c2)):
            changes[row + dr, col + dc] = rewrite(src[row, col], source, offset=(dr, dc))
        return self.write(dest, changes)

    def restructure(self, target, *, rename=None, shift=None):
        require(target in self.sheets)
        updated = {}
        for name, sheet in self.sheets.items():
            new_name = rename if name == target and rename else name
            updated[new_name] = cells = {}
            for pos, raw in sheet.items():
                if shift and name == target:
                    axis, start, count, deleting = shift
                    idx = int(axis == "col")
                    moved = displaced(pos[idx], pos[idx], start, count, deleting)
                    if moved is None:
                        continue
                    require(moved[0] <= (COLS if idx else ROWS))
                    pos = (pos[0], moved[0]) if idx else (moved[0], pos[1])
                cells[pos] = rewrite(raw, name, target=target, rename=rename, shift=shift)
        return self.commit(ReplaceSheets(self.sheets, updated))

    def execute(self, request):
        try:
            require(isinstance(request, list))
            match request:
                case ["undo"] | ["redo"]:
                    forward = request[0] == "redo"
                    source, dest = ((self.future, self.past) if forward
                                    else (self.past, self.future))
                    if not source:
                        return False
                    change = source.pop()
                    change.apply(self, forward)
                    dest.append(change)
                    return True
                case ["sheet", name]:
                    require(re.fullmatch("[A-Za-z]+", name) and name not in self.sheets)
                    return self.commit(ReplaceSheets(self.sheets, {**self.sheets, name: {}}))
                case ["rename", old, name]:
                    require(re.fullmatch("[A-Za-z]+", name) and name not in self.sheets)
                    return self.restructure(old, rename=name)
                case ["set", name, pos, raw]:
                    return self.write(name, {address(pos): raw})
                case ["batch", name, dict() as values]:
                    return self.write(name, {address(p): raw for p, raw in values.items()})
                case ["get" | "raw" as op, name, pos]:
                    sheet = self.sheets[name]
                    location = address(pos)
                    if op == "raw":
                        return sheet.get(location)
                    return self.value((name, *location))
                case ["copy", source, first, last, dest, anchor]:
                    return self.copy(source, first, last, dest, anchor)
                case ["insert" | "delete" as op, name, axis, start, count]:
                    require(axis in ("row", "col") and type(start) is type(count) is int)
                    require(start > 0 and count > 0 and
                            start + count - 1 <= (ROWS if axis == "row" else COLS))
                    return self.restructure(name, shift=(axis, start, count, op == "delete"))
                case _:
                    return False
        except (TypeError, ValueError, KeyError, OverflowError):
            return False
