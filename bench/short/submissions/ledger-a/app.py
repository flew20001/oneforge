import json
import sys


def reconcile(value):
    balance, events = value
    if balance < 0:
        return None

    amounts_by_id = {}
    for event_id, amount in events:
        if event_id in amounts_by_id:
            if amounts_by_id[event_id] != amount:
                return None
            continue

        amounts_by_id[event_id] = amount
        balance += amount
        if balance < 0:
            return None

    return balance


if __name__ == "__main__":
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    value = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(reconcile(value)))
