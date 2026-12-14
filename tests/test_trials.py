"""Checks for the stateful-workflow test helpers."""
from contextlib import contextmanager, nullcontext
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/oneforge/skills/oneforge/scripts"))
from oneforge_trials import race, unchanged, explore


class Trials(unittest.TestCase):
    def test_rejection_predicate(self):
        self.assertEqual(unchanged(dict, lambda: 409, rejected=lambda r: r == 409), 409)
        with self.assertRaisesRegex(AssertionError, "not rejected"):
            unchanged(dict, lambda: 200, rejected=lambda r: r == 409)

    def test_nested_mutation(self):
        live = {"queue":[{"ready":True}]}

        def submit():
            live["queue"][0]["ready"] = 1
            return 409
        with self.assertRaisesRegex(AssertionError, "state changed"):
            unchanged(lambda:live, submit, rejected=lambda r:r == 409)

    def test_object_order(self):
        state = {"a":1, "b":2}

        def reorder():
            state["a"] = state.pop("a")
            return False
        self.assertFalse(unchanged(lambda:state,reorder,rejected=lambda b:not b))

    def test_race_starts_together_and_preserves_order(self):
        gate = threading.Barrier(4, timeout=3)
        def member(i):
            gate.wait()
            return i,threading.get_ident()
        results = race([lambda i=i:member(i) for i in range(4)])
        self.assertEqual([r[0] for r in results],list(range(4)))
        self.assertEqual(len({r[1] for r in results}),4)

    def test_race_propagates_failure(self):
        with self.assertRaises(ZeroDivisionError):
            race([lambda:42, lambda:1/0])

    def test_invalid_request_does_not_start(self):
        seen = []
        for calls in ([lambda:seen.append(1)] * 17, [lambda:seen.append(2)], [lambda:seen.append(3), None]):
            with self.assertRaises(ValueError):
                race(calls)
        self.assertEqual([],seen)

    def test_seed_reproducibility(self):
        logs=[]
        def run():
            data=[]
            def apply(f,rng,n):
                f.append(rng.randrange(100000))
            count=explore(lambda:nullcontext(data),apply,lambda f:(f,list(f)),seeds=[7],steps=8)
            logs.append(data)
            self.assertEqual(count,9)
        run()
        run()
        self.assertEqual(logs[0],logs[1])

    def test_seed_context_and_cleanup(self):
        closed=[]
        @contextmanager
        def fixture():
            state=[0,0]
            try:
                yield state
            finally:
                closed.append(tuple(state))
        def apply(state,rng,n):
            state[0]+=1
            state[1]+=int(n!=3)
        with self.assertRaisesRegex(AssertionError,"seed=27 after 3 steps"):
            explore(fixture,apply,lambda f:f,seeds=[27],steps=8)
        self.assertEqual(closed,[(3,2)])

    def test_initial_mismatch(self):
        with self.assertRaisesRegex(AssertionError,"after 0 steps"):
            explore(nullcontext, lambda *_:None, lambda _:(True,1))

    def test_empty_runs(self):
        for kw in ({"seeds":[]},{"steps":0},{"seeds":["seed"]}):
            with self.assertRaises(ValueError):
                explore(nullcontext, lambda *_:None, lambda _:(1,1),**kw)



class TrialScript(unittest.TestCase):
    from test_ledger import Ledger
    setUp = Ledger.setUp
    cli = Ledger.cli

    def test_packaged_import(self):
        script = self.root / "checks/app.py"
        script.parent.mkdir()
        script.write_text("import os,sys\nsys.path.insert(0,os.environ['ONEFORGE_TOOLS'])\n"
                          "from oneforge_trials import race\nassert race([lambda:1,lambda:2])==[1,2]\n")
        from json import loads
        digest=loads(self.cli("resume","--json"))["snapshot"]
        self.cli("verify","--reviewed",digest)
        self.assertIn("1/1 current",self.cli("status"))
