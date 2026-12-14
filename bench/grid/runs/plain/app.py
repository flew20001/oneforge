"""One UTF-8 JSON request and one flushed response per line."""
import json
import sys

from workbook import Workbook


def main():
    book = Workbook()
    for line in sys.stdin.buffer:
        try:
            result = book.execute(json.loads(line.decode("utf-8")))
            output = json.dumps(result, allow_nan=False)
        except (ValueError, RecursionError, OverflowError):
            output = "false"
        print(output, flush=True)


if __name__ == "__main__":
    main()
