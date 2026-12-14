import json
import sys


def merge_ranges(ranges):
    if ranges is None:
        return None

    merged = []
    for start, end in sorted(ranges):
        if start > end:
            return None
        if start == end:
            continue

        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])

    return merged


if __name__ == "__main__":
    # Treat JSON integers as arbitrary precision, even beyond Python's default digit limit.
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)

    ranges = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(merge_ranges(ranges)))
