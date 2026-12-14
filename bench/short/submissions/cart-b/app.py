import json
import sys


def checkout(prices, coupon):
    if coupon < 0 or any(price < 0 for price in prices):
        return None

    sorted_prices = sorted(prices, reverse=True)
    payable = sum(sorted_prices) - sum(sorted_prices[2::3])
    taxable = max(0, payable - coupon)
    tax = (3 * taxable + 20) // 40
    return taxable + tax


if __name__ == "__main__":
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    order = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(None if order is None else checkout(*order)))
