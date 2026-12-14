import json
import sys
from collections import deque


def remaining_cost(rows):
    lots = deque()
    total = 0
    for quantity, unit_cost in rows:
        if quantity == 0:
            return None
        if quantity > 0:
            if unit_cost < 0:
                return None
            lots.append((quantity, unit_cost))
            total += quantity * unit_cost
            continue

        to_sell = -quantity
        while to_sell and lots:
            available, cost = lots.popleft()
            sold = min(available, to_sell)
            total -= sold * cost
            to_sell -= sold
            if sold < available:
                lots.appendleft((available - sold, cost))
        if to_sell:
            return None

    return total


def main():
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    rows = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(remaining_cost(rows)))


if __name__ == "__main__":
    main()
