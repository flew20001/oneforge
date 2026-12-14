"""GridShift local JSON-lines service."""
import json
import sys

from workbook import Workbook


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate field")
    return fields


def main():
    book = Workbook()
    for line in sys.stdin.buffer:
        try:
            command = json.loads(line.decode("utf-8"), object_pairs_hook=unique_fields)
            result = book.execute(command)
            reply = json.dumps(result, allow_nan=False)
        except (ValueError, TypeError, ArithmeticError, RecursionError):
            reply = "false"
        print(reply, flush=True)


if __name__ == "__main__":
    main()
