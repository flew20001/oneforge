"""Offline, same-day meeting room reservations."""
import argparse
from contextlib import closing
from datetime import date
from pathlib import Path
import re
import sqlite3
import sys

DB = Path("bookings.db")
APP_ID = 0x524F4F4D  # ROOM
SCHEMA = """CREATE TABLE bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room TEXT NOT NULL,
    day TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT NOT NULL,
    name TEXT NOT NULL,
    CHECK (start < end)
)"""
INDEX = "CREATE INDEX schedule ON bookings(room, day, start)"


def label(value):
    if not value.strip() or not value.isprintable():
        raise argparse.ArgumentTypeError("expected nonblank, printable text")
    return value.strip()


def day(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError("invalid calendar date") from None


def clock(value):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise argparse.ArgumentTypeError("expected 24-hour HH:MM")
    return value


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    book = commands.add_parser("book", help="reserve a time and print its ID")
    listing = commands.add_parser("list", help="show ID, start, end and name")
    for cmd in (book, listing):
        cmd.add_argument("room", type=label, metavar="ROOM")
        cmd.add_argument("day", type=day, metavar="YYYY-MM-DD")
    book.add_argument("start", type=clock, metavar="HH:MM")
    book.add_argument("end", type=clock, metavar="HH:MM")
    book.add_argument("name", type=label, metavar="NAME")
    cancel = commands.add_parser("cancel", help="remove a booking by ID")
    cancel.add_argument("id", metavar="ID")
    args = parser.parse_args()
    if args.action == "book" and args.start >= args.end:
        parser.error("end must be later than start on the same day")
    if args.action == "cancel":
        if not re.fullmatch("[1-9][0-9]{0,18}", args.id) or int(args.id) > 2**63 - 1:
            parser.error("expected a positive booking ID")
    return args


def check_database(db):
    if db.execute("PRAGMA application_id").fetchone()[0] == APP_ID:
        objects = db.execute("SELECT sql FROM sqlite_master WHERE name != 'sqlite_sequence'")
        if sorted(row[0] or "" for row in objects) == sorted([SCHEMA, INDEX]):
            return
    raise ValueError("unrecognized bookings.db, move it aside or restore a backup")


def run(args):
    if DB.is_symlink():
        raise ValueError("refusing a linked bookings.db")
    fresh = False
    if args.action == "book":
        try:
            DB.touch(exist_ok=False)
            fresh = True
        except FileExistsError:
            pass
    elif not DB.exists():
        if args.action == "list":
            return
        raise ValueError("booking not found")

    reading = args.action == "list"
    uri = "file:bookings.db?mode=" + ("ro" if reading else "rw")
    with closing(sqlite3.connect(uri, uri=True)) as db, db:
        # Hold the write lock across both the availability check and the insert.
        db.execute("BEGIN" if reading else "BEGIN IMMEDIATE")
        if fresh:
            db.execute(f"PRAGMA application_id = {APP_ID}")
            db.execute(SCHEMA)
            db.execute(INDEX)
        else:
            check_database(db)

        if reading:
            rows = db.execute(
                "SELECT id, start, end, name FROM bookings "
                "WHERE room=? AND day=? ORDER BY start", (args.room, args.day)
            )
            for row in rows:
                print(*row)
        elif args.action == "cancel":
            if db.execute("DELETE FROM bookings WHERE id=?", (args.id,)).rowcount != 1:
                raise ValueError("booking not found")
        else:
            slot = (args.room, args.day, args.start, args.end)
            overlap = db.execute(
                "SELECT id FROM bookings WHERE room=? AND day=? AND end>? AND start<?",
                slot,
            ).fetchone()
            if overlap:
                raise ValueError(f"conflict with booking {overlap[0]}")
            booking_id = db.execute(
                "INSERT INTO bookings(room, day, start, end, name) VALUES (?,?,?,?,?)",
                (*slot, args.name),
            ).lastrowid
    if args.action == "book":
        print(booking_id)


if __name__ == "__main__":
    try:
        run(arguments())
    except (ValueError, OSError, sqlite3.Error) as error:
        sys.exit(f"rooms: {error}")
