import json
import sys


def earliest_arrival(start, legs):
    if start < 0:
        return None

    arrival = start
    for first, period, duration in legs:
        if first < 0 or period <= 0 or duration < 0:
            return None

        if arrival <= first:
            departure = first
        else:
            intervals = (arrival - first + period - 1) // period
            departure = first + intervals * period
        arrival = departure + duration

    return arrival


if __name__ == "__main__":
    if hasattr(sys, 'set_int_max_str_digits'):
        sys.set_int_max_str_digits(0)
    start, legs = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(earliest_arrival(start, legs)))
