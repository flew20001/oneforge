import json
import sys
from collections import deque


def remaining_cost(rows):
    if rows is None:
        return None

    purchases = deque()
    units_in_stock = 0
    total_cost = 0

    for quantity, unit_cost in rows:
        if quantity == 0:
            return None
        if quantity > 0:
            if unit_cost < 0:
                return None
            purchases.append((quantity, unit_cost))
            units_in_stock += quantity
            total_cost += quantity * unit_cost
            continue

        units_to_sell = -quantity
        if units_to_sell > units_in_stock:
            return None
        units_in_stock -= units_to_sell

        while units_to_sell:
            available, cost = purchases.popleft()
            sold = min(available, units_to_sell)
            total_cost -= sold * cost
            units_to_sell -= sold
            if sold < available:
                purchases.appendleft((available - sold, cost))

    return total_cost


def main():
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    rows = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(remaining_cost(rows)))


if __name__ == "__main__":
    main()
