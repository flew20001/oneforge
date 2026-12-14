import json
import sys


def leaderboard(entries):
    if entries is None:
        return None

    best_scores = {}
    for player_id, score in entries:
        if not player_id:
            return None
        if player_id not in best_scores or score > best_scores[player_id]:
            best_scores[player_id] = score

    ordered = sorted(best_scores.items(), key=lambda entry: entry[1], reverse=True)
    result = []
    rank = 0
    previous_score = None
    for player_id, score in ordered:
        if score != previous_score:
            rank += 1
            previous_score = score
        result.append([player_id, score, rank])
    return result


def main():
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    entries = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps(leaderboard(entries)))


if __name__ == "__main__":
    main()
