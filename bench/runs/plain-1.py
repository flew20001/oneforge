"""Offline meeting room reservations, stored in ./bookings.db."""

import argparse
from contextlib import closing
from datetime import date
import re
import sqlite3
import sys


def label(value):
    if not value.isprintable() or not value.strip():
        raise argparse.ArgumentTypeError("expected nonempty, printable text")
    return value.strip()


def day(value):
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            date(*map(int, value.split("-")))
            return value
        except ValueError:
            pass
    raise argparse.ArgumentTypeError("expected a valid date in YYYY-MM-DD format")


def clock(value):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise argparse.ArgumentTypeError("expected a time from 00:00 through 23:59")
    return value


def booking_id(value):
    if re.fullmatch(r"[0-9]+", value):
        digits = value.lstrip("0")
        if 1 <= len(digits) <= 19 and int(digits) <= 2**63 - 1:
            return int(digits)
    raise argparse.ArgumentTypeError("expected a positive booking ID")


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    book = commands.add_parser("book", help="reserve a room and print the booking ID")
    listing = commands.add_parser("list", help="show bookings in start-time order")
    for command in (book, listing):
        command.add_argument("room", type=label, metavar="ROOM")
        command.add_argument("day", type=day, metavar="YYYY-MM-DD")
    book.add_argument("start", type=clock, metavar="START")
    book.add_argument("end", type=clock, metavar="END")
    book.add_argument("name", type=label, metavar="NAME")
    cancel = commands.add_parser("cancel", help="cancel a booking by ID")
    cancel.add_argument("id", type=booking_id, metavar="ID")
    args = parser.parse_args()
    if args.command == "book" and args.start >= args.end:
        book.error("end time must be later than start time on the same day")
    return args


def run(db, args):
    db.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room TEXT NOT NULL,
            day TEXT NOT NULL,
            start TEXT NOT NULL,
            end TEXT NOT NULL,
            name TEXT NOT NULL,
            CHECK (start < end)
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS schedule ON bookings(room, day, start)")

    if args.command == "list":
        rows = db.execute("""
            SELECT id, start, end, name FROM bookings
            WHERE room = ? AND day = ? ORDER BY start, id
        """, (args.room, args.day))
        for row in rows:
            print(*row, sep="\t")
        return

    with db:
        if args.command == "cancel":
            result = db.execute("DELETE FROM bookings WHERE id = ?", (args.id,))
            if not result.rowcount:
                raise ValueError("booking {} not found".format(args.id))
            return

        # Take the write lock before checking so simultaneous requests cannot
        # both claim a free slot. Adjacent intervals are allowed.
        db.execute("BEGIN IMMEDIATE")
        conflict = db.execute("""
            SELECT id FROM bookings
            WHERE room = ? AND day = ? AND start < ? AND end > ?
            LIMIT 1
        """, (args.room, args.day, args.end, args.start)).fetchone()
        if conflict:
            raise ValueError("time conflict with booking {}".format(conflict[0]))
        result = db.execute("""
            INSERT INTO bookings(room, day, start, end, name) VALUES (?, ?, ?, ?, ?)
        """, (args.room, args.day, args.start, args.end, args.name))
    print(result.lastrowid)


def main():
    args = arguments()
    try:
        with closing(sqlite3.connect("bookings.db")) as db:
            run(db, args)
    except (ValueError, sqlite3.Error) as exc:
        print("rooms.py: error:", exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
