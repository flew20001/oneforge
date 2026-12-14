import json
import sys


def split_bill(value):
    if value is None:
        return None

    cents, weights = value
    if cents < 0 or any(weight < 0 for weight in weights):
        return None

    total_weight = sum(weights)
    if total_weight == 0:
        return None

    shares = []
    remainders = []
    for weight in weights:
        share, remainder = divmod(cents * weight, total_weight)
        shares.append(share)
        remainders.append(remainder)

    leftover = cents - sum(shares)
    ranked = sorted(range(len(weights)), key=remainders.__getitem__, reverse=True)
    for index in ranked[:leftover]:
        shares[index] += 1
    return shares


if __name__ == "__main__":
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    value = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(split_bill(value)))
