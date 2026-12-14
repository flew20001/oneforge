import json
import sys


def leaderboard(rows):
    if rows is None:
        return None

    best_scores = {}
    for name, score in rows:
        if not name:
            return None
        if name not in best_scores or score > best_scores[name]:
            best_scores[name] = score

    # The stable sort keeps dictionary insertion order for ties.
    ordered = sorted(best_scores.items(), key=lambda entry: entry[1], reverse=True)
    result = []
    rank = 0
    previous_score = None
    for name, score in ordered:
        if score != previous_score:
            rank += 1
            previous_score = score
        result.append([name, score, rank])
    return result


if __name__ == "__main__":
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    rows = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(leaderboard(rows)))
