"""OneForge local acceptance ledger. Python 3.10+, standard library only."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

STATE = Path(".oneforge")
PLAN = STATE / "plan.json"
SKIP = {".oneforge", ".git", ".hg", ".svn", ".venv", "node_modules",
        "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next",
        ".cache", "coverage", ".tox"}


def snapshot():
    """Hash paths and file contents. Never follow directory links."""
    digest = hashlib.sha256()

    def walk(folder):
        for item in sorted(folder.iterdir()):
            if item.is_symlink() or getattr(item, "is_junction", lambda: False)():
                raise ValueError(f"untracked link {item} - use an isolated source copy")
            if item.is_dir():
                if item.name not in SKIP:
                    walk(item)
            elif item.is_file() and item.suffix not in {".pyc", ".pyo"}:
                data = hashlib.sha256()
                with item.open("rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 256), b""):
                        data.update(block)
                digest.update(item.as_posix().encode("utf-8") + b"\0" + data.digest())
    walk(Path("."))
    return digest.hexdigest()


def save(plan):
    STATE.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=STATE, delete=False) as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(f.name, PLAN)


def read_plan():
    if not PLAN.is_file():
        raise ValueError("No plan here. Start with init --check \"id=goal\".")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if plan["version"] != 1 or not isinstance(plan["checks"], dict) or not plan["checks"]:
        raise ValueError("Unsupported or empty plan")
    return plan


def report(plan):
    current = snapshot()
    passed = 0
    for key, item in plan["checks"].items():
        state = item["state"]
        if state == "pass" and current != item.get("hash"):
            state = "stale"
        passed += state == "pass"
        print(f'{state.upper():8} {key} | {item["goal"]}')
    for assumption in plan["assumptions"]:
        print(f"Assumed  {assumption}")
    print(f'{passed}/{len(plan["checks"])} current | {current[:12]}')
    return 0 if passed == len(plan["checks"]) else 1


def run(plan, args):
    if args.id not in plan["checks"] or not args.cmd or args.timeout < 1:
        raise ValueError("Use a known ID, a positive timeout and a command after --")
    check = plan["checks"][args.id]
    before = snapshot()
    check.update(state="running", hash=before, at=datetime.now(timezone.utc).isoformat())
    check.pop("code", None)
    check.pop("seconds", None)
    save(plan)
    start = time.monotonic()
    try:
        code = subprocess.run(args.cmd, timeout=args.timeout, stdin=subprocess.DEVNULL,
                              shell=False).returncode
        state = "pass" if code == 0 else "fail"
    except subprocess.TimeoutExpired:
        state, code = "timeout", None
    except OSError as error:
        print(error, file=sys.stderr)
        state, code = "error", None
    if state == "pass" and before != snapshot():
        state = "changed"
    check.update(state=state, code=code, seconds=round(time.monotonic() - start, 3))
    save(plan)
    print(f"{args.id} | {state.upper()} | {check['seconds']}s")
    return int(state != "pass")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("init", "add"):
        p = sub.add_parser(action)
        p.add_argument("--check", action="append", required=True, metavar="ID=GOAL")
        p.add_argument("--assume", action="append", default=[])
    sub.add_parser("status")
    sub.add_parser("report")
    p = sub.add_parser("run")
    p.add_argument("--timeout", type=int, default=120)
    p.add_argument("id")
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if STATE.is_symlink() or PLAN.is_symlink() or getattr(STATE, "is_junction", lambda: False)():
        raise ValueError("Linked ledger paths are unsupported")
    if args.action == "init":
        if PLAN.exists():
            raise ValueError("Existing plan. Use status or add.")
        plan = dict(version=1, assumptions=[], checks={})
    else:
        plan = read_plan()
    if args.action == 'report':
        from report import render
        return render(plan, snapshot())
    if args.action == 'status':
        return report(plan)
    if args.action == "run":
        return run(plan, args)
    for spec in args.check:
        key, _, goal = spec.partition("=")
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", key) or not goal.strip():
            raise ValueError("Expected id=goal with a short lowercase ID")
        if key in plan["checks"]:
            raise ValueError(f"Duplicate ID {key}")
        plan["checks"][key] = dict(goal=goal.strip(), state="pending")
    plan["assumptions"].extend(args.assume)
    save(plan)
    print(f"Saved {len(plan['checks'])} checks to {PLAN}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print(f"OneForge | {exc}", file=sys.stderr)
        sys.exit(2)
