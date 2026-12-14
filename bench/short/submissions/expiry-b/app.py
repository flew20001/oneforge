import json
import sys


def cache_hits(request):
    if request is None:
        return None

    ttl, requests = request
    if ttl < 0:
        return None

    previous_time = 0
    expiry_by_key = {}
    hits = []
    for time, key in requests:
        if time < previous_time:
            return None
        previous_time = time

        expiry = expiry_by_key.get(key)
        hit = expiry is not None and time < expiry
        hits.append(hit)
        if not hit:
            expiry_by_key[key] = time + ttl

    return hits


if __name__ == "__main__":
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(cache_hits(request)))
