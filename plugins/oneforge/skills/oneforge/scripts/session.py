"""Local source snapshots, writer coordination and resumable state."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import stat

STATE = Path(".oneforge")
PLAN = STATE / "plan.json"
SKIP = {".oneforge", ".git", ".hg", ".svn", ".venv", "node_modules",
        "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next",
        ".cache", "coverage", ".tox"}


def linked(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


@contextmanager
def writer():
    """One writer per ledger. OS releases the lock on process exit."""
    STATE.mkdir(exist_ok=True)
    path = STATE / "writer.lock"
    if linked(path):
        raise ValueError("Linked lock file")
    with path.open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("Another OneForge operation is active or locking failed") from exc
        yield


def scan():
    # Preserve v1 byte order so old successful checks remain current.
    digest = hashlib.sha256()
    files = {}

    def walk(folder):
        for item in sorted(folder.iterdir()):
            if linked(item):
                raise ValueError(f"Linked path {item} - use an isolated source copy")
            if item.is_dir():
                if item.name not in SKIP:
                    walk(item)
            elif item.is_file() and item.suffix not in {".pyc", ".pyo"}:
                data = hashlib.sha256()
                with item.open("rb") as stream:
                    for block in iter(lambda: stream.read(262144), b""):
                        data.update(block)
                files[item.as_posix()] = data.hexdigest()
                digest.update(item.as_posix().encode("utf-8") + b"\0" + data.digest())
    walk(Path("."))
    return digest.hexdigest(), files


def state_of(check, current):
    if check["state"] == "pass" and check.get("hash") != current:
        return "stale"
    return check["state"]


def checkpoint(plan, args):
    digest, files = scan()
    if not args.summary.strip() or not args.next.strip():
        raise ValueError("Supply a summary and next step")
    decisions = plan.get("checkpoint", {}).get("decisions", []) + args.decision
    plan["checkpoint"] = dict(summary=args.summary, next=args.next,
                              decisions=list(dict.fromkeys(decisions)),
                              at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                              hash=digest, files=files)


def resume(plan):
    digest, files = scan()
    previous = plan.get("checkpoint")
    changes = None
    if previous:
        old = previous["files"]
        changes = dict(added=sorted(files.keys() - old.keys()),
                       removed=sorted(old.keys() - files.keys()),
                       modified=sorted(k for k in files.keys() & old.keys() if files[k] != old[k]))
    checks = []
    for key, item in plan["checks"].items():
        script = f"checks/{key}.py"
        checks.append(dict(id=key, goal=item["goal"], state=state_of(item, digest),
                           script=script if script in files else None))
    return dict(snapshot=digest, checkpoint={k: v for k, v in (previous or {}).items()
                                            if k in ("at", "summary", "next", "decisions")},
                changes=changes, assumptions=plan["assumptions"], checks=checks,
                outstanding=[c["id"] for c in checks if c["state"] != "pass"])


def show(data):
    print("Snapshot", data["snapshot"])
    prev = data["checkpoint"]
    if prev:
        print("Saved", prev["at"], "|", prev["summary"])
        for choice in prev["decisions"]:
            print("Decision", choice)
        print("Next", prev["next"])
        for action, paths in data["changes"].items():
            if paths:
                print(action.upper(), len(paths), "|", ", ".join(paths[:12]))
    else:
        print("No checkpoint yet. Compare files after the first checkpoint.")
    for assumption in data["assumptions"]:
        print("Assumed", assumption)
    for check in data["checks"]:
        print(f"{check['state'].upper():8} {check['id']} | {check['goal']} | "
              f"{check['script'] or 'manual command'}")
    print("Outstanding", ", ".join(data["outstanding"]) or "none")
