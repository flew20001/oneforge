import json
from pathlib import Path
from random import Random
import subprocess
import sys
import unittest

from formula import displaced
from workbook import Workbook


class TestWorkbook(unittest.TestCase):
    def setUp(self):
        self.book = Workbook()
        self.ok("sheet", "Plan")

    def call(self, *args):
        return self.book.execute(list(args))

    def ok(self, *args):
        self.assertIs(self.call(*args), True, args[:2])

    def get(self, pos, sheet="Plan"):
        return self.call("get", sheet, pos)

    def raw(self, pos, sheet="Plan"):
        return self.call("raw", sheet, pos)

    def put(self, pos, value, sheet="Plan"):
        self.ok("set", sheet, pos, value)

    def batch(self, cells):
        self.ok("batch", "Plan", cells)

    def test_protocol(self):
        requests = ['{', 'true', '["sheet","Plan"]', '["get","Plan","A1"]',
                    '["set","Plan","A1","晴天"]', '["get","Plan","A1"]',
                    '["set","Plan","A1","=1<2"]', '["get","Plan","A1"]']
        child = subprocess.run([sys.executable, str(Path(__file__).with_name("app.py"))],
                               input="\n".join(requests), capture_output=True,
                               encoding="utf-8", timeout=10, check=True)
        self.assertEqual(child.stderr, "")
        self.assertEqual([json.loads(line) for line in child.stdout.splitlines()],
                         [False, False, True, None, True, "晴天", True, True])

    def test_precedence_and_scalars(self):
        cases = [
            ("1 + 2 * 3 ^ 2", 19), ("-2^2", -4), ("(-2)^2", 4),
            ("2^-2", .25), ("2^-2^2", 1/16), ("2^3^2", 512),
            ("20/5/2", 2), ("1-2-3", -4), (" -- +- .5 + 1.", .5),
            ('2+3 & 6 / 3 = "52"', True), ('"b" > "a"', True),
            ('"abc" <> "abc"', False), ("3 <= 3", True), ("4 >= 5", False),
            ('"a""b" & " c " & B1 & 3.0', 'a"b c 3'),
            ("B1", None), ("-B1+1", 1), ('"3"*2', "#VALUE!"),
            ("1/0+#REF!", "#DIV/0!"), ("#REF!+1/0", "#REF!"),
            ("iF(2=1,1/0,6)", 6), ("IF(0,1/0,2)", 2),
            ("iferror(1,1/0)", 1), ("IFERROR(1/0,5)", 5),
            ('IFERROR("#REF!",9)', "#REF!"), ('IFERROR(#REF!,9)', 9),
        ]
        for expr, expected in cases:
            with self.subTest(expr=expr):
                self.put("A1", "=" + expr)
                actual = self.get("A1")
                if isinstance(expected, bool):
                    self.assertIs(actual, expected)
                else:
                    self.assertEqual(actual, expected)

    def test_aggregates_and_real_errors(self):
        self.batch({"A1": 2, "A2": "#REF!", "A3": "=2<3", "A5": 8,
                    "B1": "=sUm(A1:A5, A1, A1:A5, 3*2)", "B2": "=MIN(A1:A5)",
                    "B3": "=COUNT(A1:A5)", "B4": "=MaX(A1:A5)",
                    "B5": "=AVERAGE(A1:A5)", "B6": "=AVERAGE(A2:A4)",
                    "B7": "=MAX(A2:A4)", "B8": "=IFERROR(A2,0)"})
        self.assertEqual([self.get(f"B{i}") for i in range(1, 9)],
                         [28, 2, 2, 8, 5, "#DIV/0!", 0, "#REF!"])
        self.batch({"C2": "=#REF!", "D1": "=1/0", "E1": "=COUNT(C1:D2)",
                    "E2": "=SUM(C2, C1:D2)"})
        self.assertEqual(self.get("E1"), "#DIV/0!")
        self.assertEqual(self.get("E2"), "#REF!")

    def test_copy_overlap_and_history(self):
        self.batch({"A1": 2, "B1": "=A1+3", "D1": 4})
        self.ok("copy", "Plan", "A1", "C1", "Plan", "B1")
        self.assertEqual([self.raw(c) for c in ("A1", "B1", "C1", "D1")],
                         [2, 2, "=B1+3", None])
        self.assertEqual(self.get("C1"), 5)
        self.ok("undo")
        self.assertEqual(self.get("B1"), 5)
        self.assertEqual(self.get("D1"), 4)
        self.ok("redo")
        self.assertIsNone(self.get("D1"))

    def test_copy_cross_sheet(self):
        self.ok("sheet", "Data")
        self.put("C3", 10, "Data")
        self.batch({"A1": 1, "B2": '= A1 + $A1 + A$1 + $A$1 + SuM( Plan!$A1 : B$8 )',
                    "D2": "=B2"})
        self.ok("copy", "Plan", "B2", "B2", "Data", "D4")
        self.assertEqual(self.raw("D4", "Data"),
                         '= C3 + $A3 + C$1 + $A$1 + SuM( Plan!$A3 : D$8 )')
        self.assertEqual(self.get("D4", "Data"), 10)
        self.assertEqual(self.raw("D2"), "=B2")
        self.ok("copy", "Plan", "B2", "B2", "Data", "A1")
        self.assertEqual(self.raw("A1", "Data"),
                         '= #REF! + #REF! + #REF! + $A$1 + SuM( #REF! )')
        self.put("B3", "=Data!ZZZ1 + SUM(Data!A1:A1000000)")
        self.ok("copy", "Plan", "B3", "B3", "Plan", "C4")
        self.assertEqual(self.raw("C4"), "=#REF! + SUM(#REF!)")

    def test_rename_and_structural_spelling(self):
        self.ok("sheet", "plan")
        self.put("A1", '=SUM( Plan ! $A$2 : B$5, plan!A1 ) & "Plan!A1 ""Plan!"""', "plan")
        self.put("D6", "= A1 + Plan!$A$3 + plan!A3")
        self.ok("rename", "Plan", "Next")
        self.assertEqual(self.raw("A1", "plan"),
                         '=SUM( Next ! $A$2 : B$5, plan!A1 ) & "Plan!A1 ""Plan!"""')
        self.ok("insert", "Next", "row", 3, 2)
        self.assertEqual(self.raw("D8", "Next"), "= A1 + Next!$A$5 + plan!A3")
        self.assertEqual(self.raw("A1", "plan"),
                         '=SUM( Next ! $A$2 : B$7, plan!A1 ) & "Plan!A1 ""Plan!"""')
        self.ok("delete", "Next", "row", 3, 5)
        self.assertEqual(self.raw("D3", "Next"), "= A1 + #REF! + plan!A3")
        self.ok("delete", "Next", "col", 1, 1)
        self.assertEqual(self.raw("A1", "plan"),
                         '=SUM( Next ! $A$2 : A$2, plan!A1 ) & "Plan!A1 ""Plan!"""')
        self.ok("delete", "Next", "col", 1, 1)
        self.assertEqual(self.raw("A1", "plan"),
                         '=SUM( #REF!, plan!A1 ) & "Plan!A1 ""Plan!"""')
        for _ in range(5):
            self.ok("undo")
        self.assertEqual(self.raw("D6"), "= A1 + Plan!$A$3 + plan!A3")

    def test_interval_against_enumerated_cells(self):
        for lo in range(1, 9):
            for hi in range(lo, 9):
                for start in range(1, 10):
                    for count in range(1, 10):
                        for deleting in (True, False):
                            moved = []
                            for i in range(lo, hi + 1):
                                if i < start:
                                    moved.append(i)
                                elif not deleting:
                                    moved.append(i + count)
                                elif i >= start + count:
                                    moved.append(i - count)
                            self.assertEqual(displaced(lo, hi, start, count, deleting),
                                             (min(moved), max(moved)) if moved else None)

    def test_active_cycles_and_recovery(self):
        self.batch({"A1": 0, "B1": "=IF(A1,C1,7)", "C1": "=IFERROR(B1,9)",
                    "D1": "=IFERROR(SUM(B1:C1),5)", "E1": "=IF(0,E1,D1)",
                    "F1": "=IFERROR(7,F1)", "G1": "=IFERROR(#REF!,B1)"})
        self.assertEqual(self.get("E1"), 14)
        self.put("A1", 1)
        for pos in ("D1", "B1", "C1", "E1", "G1"):
            self.assertEqual(self.get(pos), "#CYCLE!")
        self.assertEqual(self.get("F1"), 7)
        self.ok("undo")
        self.assertEqual(self.get("E1"), 14)
        self.ok("redo")
        self.assertEqual(self.get("D1"), "#CYCLE!")
        self.put("C1", 3)
        self.assertEqual(self.get("E1"), 6)
        self.assertEqual(self.get("G1"), 3)

    def test_cycle_overrides_ordinary_errors(self):
        self.batch({"A1": "=IFERROR(1/0+B1,3)", "B1": "=SUM(#REF!,A1,7)",
                    "C1": "=IFERROR(B1,9)"})
        self.assertEqual(self.get("C1"), "#CYCLE!")
        self.put("B1", 1)
        self.assertEqual(self.get("A1"), 3)
        self.ok("undo")
        self.assertEqual(self.get("A1"), "#CYCLE!")
        self.put("A1", 2)
        self.assertEqual(self.get("C1"), 9)

    def test_sparse_and_edges(self):
        self.ok("sheet", "Data")
        self.put("A1", "=SUM(Data!A1:ZZZ1000000)")
        self.assertEqual(self.get("A1"), 0)
        self.put("ZZZ1000000", 7, "Data")
        self.assertEqual(self.get("A1"), 7)
        self.put("B10", "=Plan!A1", "Data")
        self.assertEqual(self.get("A1"), "#CYCLE!")
        self.put("B10", None, "Data")
        self.assertEqual(self.get("A1"), 7)
        self.ok("copy", "Data", "A1", "ZZZ1000000", "Plan", "A1")
        self.assertIsNone(self.raw("A1"))
        self.assertEqual(self.get("ZZZ1000000"), 7)

    def test_invalid_inputs_atomic_preserve_redo(self):
        self.put("A1", 1)
        self.put("A1", 2)
        self.ok("undo")
        bad = [
            [], ["sheet", "Plan"], ["sheet", ""], ["sheet", "Sheet1"],
            ["rename", "Plan", "Plan"], ["rename", "Missing", "X"],
            ["set", "Plan", "C1", []], ["set", "Plan", "C1", True],
            ["get", "Other", "A1"], ["raw", "Plan", "A1", 1],
            ["insert", "Plan", "col", 0, 1], ["insert", "Plan", "cols", 1, 1],
            ["delete", "Plan", "row", 3, 0], ["delete", "Plan", "col", 18278, 2],
            ["copy", "Plan", "B1", "A2", "Plan", "A1"],
            ["copy", "Plan", "A1", "B2", "Plan", "ZZZ1000000"],
            ["copy", "Plan", "A1", "B2", "Missing", "A1"],
        ]
        bad += [["batch", "Plan", {"A1": 4, p: 3}] for p in
                ("a1", "$A1", "A0", "A01", "A1000001", "AAAA1", "A1 ", "")]
        bad += [["batch", "Plan", {"A1": 10, "B1": "=" + expr}] for expr in
                ("", "+", "foo", "()", "1(", "(1", "1)", "1,2", "1+*2", "2 3",
                 "SUM()", "IF(1,2)", "IFERROR(1,2,3)", "SUM(,1)", "MIN(1,)",
                 "MAX(1,,2)", "B2:A1", "SUM(B2:A2)", "SUM(A1:Plan!B2)", "A1:A4",
                 "IF(1,A1:A4,1)", "SUM(A1:A2+3)", "C0", "A1000001", '"abc',
                 "IF(0,Missing!A1,2)", "A1A1", "__import__('os')", "SUM(1;2)")]
        for request in bad:
            self.assertIs(self.book.execute(request), False, request)
            self.assertEqual(self.get("A1"), 1)
        self.ok("redo")
        self.assertEqual(self.get("A1"), 2)
        self.ok("undo")
        self.put("A1", 1)
        self.assertIs(self.call("redo"), False)

    def test_long_history(self):
        self.assertFalse(self.call("redo"))
        for i in range(1, 13):
            self.put("A1", i)
            self.ok("insert", "Plan", "row", 1, 1)
        for i in reversed(range(1, 13)):
            self.ok("undo")
            self.assertEqual(self.get("A1"), i)
            self.ok("undo")
        self.ok("undo")
        self.assertFalse(self.call("undo"))
        for _ in range(25):
            self.ok("redo")
        self.assertEqual([self.get(f"A{i}") for i in range(2, 14)], list(range(12, 0, -1)))

    def test_cache_matches_full_recalculation(self):
        rng = Random(54234)
        cold = Workbook()
        cold.execute(["sheet", "Plan"])

        def key():
            return rng.choice("ABCD") + str(rng.randint(1, 10))

        def value():
            return rng.choice([0, 1, 2, None, "ok", f"={key()}", f"={key()}+{key()}",
                               f"=IF({key()},{key()},{key()})",
                               f"=IFERROR({key()},{key()})", f"=SUM({key()},A1:B5)",
                               "=SUM(C1:C400)", f"=IF({key()}<>0,{key()},1/0)"])

        for _ in range(500):
            action = rng.choice([
                ["set", "Plan", key(), value()],
                ["batch", "Plan", {key(): value() for _ in range(4)}],
                ["copy", "Plan", "A1", "A2", "Plan", key()],
                ["undo"], ["redo"],
            ])
            self.assertEqual(self.book.execute(action), cold.execute(action))
            for _ in range(5):
                cell = key()
                cold.reset_cache()
                actual, expected = self.get(cell), cold.execute(["get", "Plan", cell])
                self.assertEqual(actual, expected, cell)
                self.assertIs(type(actual), type(expected), cell)

    def test_cross_sheet_invalidation(self):
        self.ok("sheet", "Data")
        self.batch({"A1": "=IF(Data!A1,Data!B1,Data!C1)",
                    "B1": "=SUM(Data!A1:C1,A1)"})
        self.assertIsNone(self.get("A1"))
        self.assertEqual(self.get("B1"), 0)
        self.ok("batch", "Data", {"A1": 1, "B1": 7, "C1": 5})
        self.assertEqual(self.get("B1"), 20)
        self.put("A1", 0, "Data")
        self.assertEqual(self.get("A1"), 5)
        self.assertEqual(self.get("B1"), 17)
        self.ok("insert", "Data", "col", 2, 1)
        self.assertEqual(self.raw("B1"), "=SUM(Data!A1:D1,A1)")
        self.put("B1", 2, "Data")
        self.assertEqual(self.get("B1"), 19)
        self.ok("delete", "Data", "col", 2, 2)
        self.assertEqual(self.raw("A1"), "=IF(Data!A1,#REF!,Data!B1)")
        self.assertEqual(self.get("B1"), 10)
        self.ok("undo")
        self.assertEqual(self.get("B1"), 19)

    def test_large_literal_rectangles(self):
        rng = Random(7821)
        self.ok("sheet", "Data")
        positions = [f"{col}{i}" for i in range(3, 153) for col in "BCD"]
        model = {p: rng.randrange(-1000, 1000) for p in positions}
        self.ok("batch", "Data", model.copy())
        names = ["SUM", "MIN", "MAX", "COUNT", "AVERAGE"]
        self.batch({op[0] + str(i): f"={op}(Data!B3:D152)"
                    for i, op in enumerate(names, 1)})

        def verify():
            nums = [model[p] for p in positions if type(model[p]) in (int, float)]
            expected = [sum(nums), min(nums, default=0), max(nums, default=0),
                        len(nums), sum(nums) / len(nums) if nums else "#DIV/0!"]
            for i, (op, value) in enumerate(zip(names, expected), 1):
                actual = self.get(op[0] + str(i))
                self.assertEqual(actual, value)
                self.assertIs(type(actual), type(value))

        verify()
        for i in range(120):
            before = model.copy()
            for _ in range(3):
                p = rng.choice(positions)
                choices = [None, "ignore", rng.randrange(-100, 100)]
                if i >= 60:
                    choices.extend([0.1, -1e18, 1e18])
                model[p] = rng.choice(choices)
                self.put(p, model[p], "Data")
            verify()
            after = model
            for op, model in (("undo", before), ("redo", after)):
                for _ in range(3):
                    self.ok(op)
                verify()
        self.ok("insert", "Data", "row", 30, 4)
        verify()
        self.ok("undo")
        verify()
        self.ok("batch", "Data", dict.fromkeys(positions))
        model = dict.fromkeys(positions)
        verify()

    def test_large_range_switch_to_formulas(self):
        self.batch({"A1": 3, "A500": 4, "B1": "=IFERROR(SUM(A1:A500),42)",
                    "C1": "=B1*2", "D1": 10})
        self.assertEqual(self.get("C1"), 14)
        self.put("A3", "=D1")
        self.assertEqual(self.get("C1"), 34)
        self.put("D1", 12)
        self.assertEqual(self.get("C1"), 38)
        self.put("A3", "=C1")
        self.assertEqual(self.get("C1"), "#CYCLE!")
        self.put("A3", "=1/0")
        self.assertEqual(self.get("C1"), 84)
        self.put("A3", None)
        self.assertEqual(self.get("C1"), 14)
        self.put("A1", 9)
        self.ok("undo")
        self.assertIs(self.call("batch", "Plan", {"A1": 0, "A2": "=bad"}), False)
        self.assertEqual(self.get("C1"), 14)
        self.ok("redo")
        self.assertEqual(self.get("C1"), 26)

    def test_deep_and_shared(self):
        limit = sys.getrecursionlimit()
        chain = {f"A{i}": f"=A{i+1}+1" for i in range(1, 8001)}
        chain["A8001"] = 1
        self.batch(chain)
        self.assertEqual(self.get("A1"), 8001)
        self.put("A8001", "=A1")
        self.assertEqual(self.get("A1"), "#CYCLE!")
        self.ok("undo")
        self.assertEqual(self.get("A1"), 8001)
        self.batch({f"B{i}": "=A1+1" for i in range(1, 2001)})
        self.put("C1", "=SUM(B1:B2000)")
        self.assertEqual(self.get("C1"), 8002 * 2000)
        self.put("A8001", 3)
        self.assertEqual(self.get("C1"), 8004 * 2000)
        self.put("D1", "=" + "(" * 5000 + "1" + ")" * 5000 + "+1" * 5000)
        self.assertEqual(self.get("D1"), 5001)
        self.assertEqual(sys.getrecursionlimit(), limit)


if __name__ == "__main__":
    unittest.main()
