"""Offline meeting room reservations, stored in the current directory."""

import argparse
from contextlib import closing
from datetime import date
from pathlib import Path
import re
import sqlite3
import sys


def label(value):
    if not value.strip() or not value.isprintable():
        raise argparse.ArgumentTypeError("use a nonblank, single-line name")
    return value.strip()


def day(value):
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    raise argparse.ArgumentTypeError("use a valid calendar date in YYYY-MM-DD form")


def clock(value):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise argparse.ArgumentTypeError("use 24-hour HH:MM from 00:00 to 23:59")
    return value


def booking_id(value):
    if re.fullmatch(r"[0-9]{1,19}", value) and 0 < int(value) < 2**63:
        return int(value)
    raise argparse.ArgumentTypeError("expected a positive integer booking ID")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command")
    book = commands.add_parser("book", help="reserve a room and print its ID")
    listing = commands.add_parser("list", help="show a day's reservations by time")
    for sub in (book, listing):
        sub.add_argument("room", type=label, metavar="ROOM")
        sub.add_argument("day", type=day, metavar="YYYY-MM-DD")
    book.add_argument("start", type=clock, metavar="START", help="HH:MM inclusive")
    book.add_argument("end", type=clock, metavar="END", help="HH:MM exclusive")
    book.add_argument("name", type=label, metavar="NAME")
    cancel = commands.add_parser("cancel", help="delete one booking by ID")
    cancel.add_argument("id", type=booking_id, metavar="ID")
    args = parser.parse_args()
    if args.command == "book" and args.start >= args.end:
        parser.error("end must be later than start on the same day")
    return args


DATABASE = Path("bookings.db")
SCHEMA = """CREATE TABLE bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room TEXT NOT NULL, day TEXT NOT NULL,
    start TEXT NOT NULL, end TEXT NOT NULL, name TEXT NOT NULL,
    CHECK (start < end),
    UNIQUE (room, day, start)
)"""


def check_database(db, command):
    # Check the first release's schema inside the same transaction as the
    # operation. A different program might also have a bookings table.
    db.execute("BEGIN" if command == "list" else "BEGIN IMMEDIATE")
    objects = db.execute("""
        SELECT sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*'
    """).fetchall()
    if not objects and command == "book" and DATABASE.stat().st_size == 0:
        db.execute(SCHEMA)
    elif len(objects) != 1 or (objects[0][0] or "").split() != SCHEMA.split():
        raise ValueError("unrecognized bookings.db schema; check your working directory")


def execute(db, args):
    check_database(db, args.command)
    if args.command == "cancel":
        if not db.execute("DELETE FROM bookings WHERE id = ?", (args.id,)).rowcount:
            raise ValueError(f"booking {args.id} does not exist")
        return None

    key = (args.room, args.day)
    if args.command == "list":
        rows = db.execute("""
            SELECT id, start, end, name FROM bookings
            WHERE room = ? AND day = ? ORDER BY start
        """, key)
        for row in rows:
            print(*row, sep="\t")
        return None

    # Fixed-width HH:MM strings sort in time order. Adjacent endpoints are free.
    conflict = db.execute("""
        SELECT id FROM bookings
        WHERE room = ? AND day = ? AND start < ? AND end > ?
        LIMIT 1
    """, (*key, args.end, args.start)).fetchone()
    if conflict:
        raise ValueError(f"time conflicts with booking {conflict[0]}")
    return db.execute("""
        INSERT INTO bookings (room, day, start, end, name) VALUES (?, ?, ?, ?, ?)
    """, (*key, args.start, args.end, args.name)).lastrowid


def main():
    args = parse_args()
    try:
        if DATABASE.is_symlink() or (DATABASE.exists() and DATABASE.stat().st_nlink > 1):
            raise ValueError("refusing linked bookings.db; use a dedicated local file")
        if args.command != "book" and not DATABASE.exists():
            if args.command == "list":
                return 0
            raise ValueError(f"booking {args.id} does not exist")
        mode = {"book": "rwc", "list": "ro", "cancel": "rw"}[args.command]
        with closing(sqlite3.connect(f"file:bookings.db?mode={mode}", uri=True)) as db, db:
            new_id = execute(db, args)
        if new_id is not None:
            print(new_id)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"rooms: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
