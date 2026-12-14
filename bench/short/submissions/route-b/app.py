import json
import sys


def earliest_arrival(route):
    if route is None:
        return None

    arrival, legs = route
    if arrival < 0:
        return None

    for leg in legs:
        if not isinstance(leg, list) or len(leg) != 3:
            return None
        first, period, duration = leg
        if any(type(value) is not int for value in leg):
            return None
        if first < 0 or period <= 0 or duration < 0:
            return None

        if arrival <= first:
            departure = first
        else:
            departure = arrival + (first - arrival) % period
        arrival = departure + duration

    return arrival


def main():
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    route = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(earliest_arrival(route)))


if __name__ == "__main__":
    main()
