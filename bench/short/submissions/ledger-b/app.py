"""Reconcile one ledger supplied as UTF-8 JSON."""

import json
import sys


def reconcile(opening, events):
    balance = opening
    if balance < 0:
        return None

    amounts = {}
    for event_id, delta in events:
        if event_id in amounts:
            if amounts[event_id] != delta:
                return None
            continue

        amounts[event_id] = delta
        balance += delta
        if balance < 0:
            return None

    return balance


if __name__ == "__main__":
    # Keep JSON integers exact even beyond Python's default decimal digit limit.
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    opening, events = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(reconcile(opening, events)))
