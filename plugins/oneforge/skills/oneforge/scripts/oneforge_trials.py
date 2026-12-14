"""Small local test helpers. Never call live services with these probes."""
from concurrent.futures import ThreadPoolExecutor
from json import dumps
from random import Random
from threading import Barrier


def _encode(value):
    return dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def unchanged(snapshot, action, *, rejected):
    """Require rejection AND unchanged public state, including nested mutable values."""
    before = _encode(snapshot())
    result = action()
    if not rejected(result):
        raise AssertionError("Action was not rejected as expected")
    if _encode(snapshot()) != before:
        raise AssertionError("Observable state changed on rejection")
    return result


def race(actions, *, ready_timeout=5):
    """Run 2..16 independent bounded test calls at a barrier. Return in input order."""
    actions = tuple(actions)
    if not 2 <= len(actions) <= 16 or not all(callable(a) for a in actions):
        raise ValueError("Provide 2 to 16 callable actions")
    if ready_timeout <= 0:
        raise ValueError("Barrier timeout must be positive")
    barrier = Barrier(len(actions), timeout=ready_timeout)

    def invoke(action):
        barrier.wait()
        return action()

    with ThreadPoolExecutor(max_workers=len(actions)) as executor:
        return list(executor.map(invoke, actions))


def explore(make_fixture, step, observe, *, seeds=range(6), steps=20):
    """Compare an independent model with a system in a fresh context per seed."""
    if type(steps) is not int or steps < 1:
        raise ValueError("Provide a positive integer step count")
    count = 0
    for seed in seeds:
        if type(seed) is not int:
            raise ValueError("Seeds must be integers")
        rng = Random(seed)
        with make_fixture() as fixture:
            for n in range(steps + 1):
                try:
                    if n:
                        step(fixture, rng, n)
                    expected, actual = observe(fixture)
                    if _encode(expected) != _encode(actual):
                        raise AssertionError("Expected and observed state differ")
                except Exception as error:
                    raise AssertionError(f"Reproduce seed={seed} after {n} steps") from error
                count += 1
    if not count:
        raise ValueError("Supply at least one seed")
    return count
