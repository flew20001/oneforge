import json
import sys


def checkout(prices, coupon):
    if coupon < 0 or any(price < 0 for price in prices):
        return None

    ordered = sorted(prices, reverse=True)
    payable = sum(ordered) - sum(ordered[2::3])
    subtotal = max(0, payable - coupon)
    # Tax is 3/40 of the subtotal. Adding 20 rounds half up.
    tax = (3 * subtotal + 20) // 40
    return subtotal + tax


def main():
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    prices, coupon = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(checkout(prices, coupon)))


if __name__ == "__main__":
    main()
