import json
import sys


def cache_hits(request):
    if request is None:
        return None

    ttl, accesses = request
    if ttl < 0:
        return None

    previous_time = 0
    expires_at = {}
    hits = []

    for time, key in accesses:
        if time < previous_time:
            return None
        previous_time = time

        hit = time < expires_at.get(key, 0)
        hits.append(hit)
        if not hit:
            expires_at[key] = time + ttl

    return hits


if __name__ == "__main__":
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(cache_hits(request)))
