"""OneForge local acceptance ledger. Python 3.10+, standard library only."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

from session import STATE, PLAN, linked, writer, scan, state_of, checkpoint, resume, show


def save(plan):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=STATE, delete=False) as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(f.name, PLAN)


def valid_id(key):
    return bool(re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", key))


def read_plan():
    if not PLAN.is_file():
        raise ValueError("No plan here. Start with init --check \"id=goal\".")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if plan["version"] != 1 or not isinstance(plan["checks"], dict) or not plan["checks"]:
        raise ValueError("Unsupported or empty plan")
    for key, item in plan["checks"].items():
        if not valid_id(key) or not isinstance(item["goal"], str) or not isinstance(item["state"], str):
            raise ValueError("Invalid plan entry")
    return plan


def status(plan):
    current, _ = scan()
    passed = 0
    for key, item in plan["checks"].items():
        state = state_of(item, current)
        passed += state == "pass"
        print(f'{state.upper():8} {key} | {item["goal"]}')
    for assumption in plan["assumptions"]:
        print(f"Assumed  {assumption}")
    for item in plan.get("external_review", []):
        print("Outside local checks |", item)
    print(f'{passed}/{len(plan["checks"])} current | {current[:12]}')
    return 0 if passed == len(plan["checks"]) else 1


def run(plan, key, cmd, timeout, reviewed=None):
    if key not in plan["checks"] or not cmd or timeout < 1:
        raise ValueError("Use a known ID, a positive timeout and a command after --")
    before, _ = scan()
    if reviewed is not None and reviewed != before:
        raise ValueError("Source changed. Review the checks again.")
    check = plan["checks"][key]
    check.update(state="running", hash=before, at=datetime.now(timezone.utc).isoformat())
    check.pop("code", None)
    check.pop("seconds", None)
    save(plan)
    start = time.monotonic()
    try:
        code = subprocess.run(cmd, timeout=timeout, stdin=subprocess.DEVNULL,
                              shell=False, env={**os.environ, "ONEFORGE_TOOLS": str(Path(__file__).resolve().parent)}).returncode
        state = "pass" if code == 0 else "fail"
    except subprocess.TimeoutExpired:
        state, code = "timeout", None
    except OSError as error:
        print(error, file=sys.stderr)
        state, code = "error", None
    if state == "pass" and before != scan()[0]:
        state = "changed"
    check.update(state=state, code=code, seconds=round(time.monotonic() - start, 3))
    save(plan)
    print(f"{key} | {state.upper()} | {check['seconds']}s", flush=True)
    return int(state != "pass")


def verify(plan, args):
    keys = list(dict.fromkeys(args.ids or plan["checks"]))
    digest, files = scan()
    if args.reviewed != digest:
        raise ValueError("Review the current sources and use the full snapshot from resume")
    for key in keys:
        if key not in plan["checks"] or f"checks/{key}.py" not in files:
            raise ValueError(f"No matching check and script for {key}. Use run for other commands.")
    result = 0
    for key in keys:
        cmd = [sys.executable, "-E", "-B", f"checks/{key}.py"]
        result |= run(plan, key, cmd, args.timeout, digest)
        if scan()[0] != digest:
            print("Source changed during verification. Remaining checks stopped.", file=sys.stderr)
            return 1
    return result


def execute(args):
    if args.action == "brief":
        from brief import draft
        plan = draft(args.text, args.profile, args.tenancy, args.omit, args.check)
        if args.apply:
            if PLAN.exists():
                raise ValueError("Existing plan. Use resume or add.")
            save(plan)
        print(json.dumps(plan, indent=2))
        return 0
    if args.action == "init":
        if PLAN.exists():
            raise ValueError("Existing plan. Use status or add.")
        plan = dict(version=1, assumptions=[], checks={})
    else:
        plan = read_plan()
    if args.action == "report":
        from report import render
        return render(plan, scan()[0])
    if args.action == "status":
        return status(plan)
    if args.action == "run":
        return run(plan, args.id, args.cmd, args.timeout)
    if args.action == "verify":
        return verify(plan, args)
    if args.action == "checkpoint":
        checkpoint(plan, args)
        save(plan)
        print("Checkpoint saved", plan["checkpoint"]["hash"][:12])
        return 0
    if args.action == "resume":
        data = resume(plan)
        if args.json:
            print(json.dumps(data))
        else:
            show(data)
        return 0
    for spec in args.check:
        key, _, goal = spec.partition("=")
        if not valid_id(key) or not goal.strip():
            raise ValueError("Expected id=goal with a short lowercase ID")
        if key in plan["checks"]:
            raise ValueError(f"Duplicate ID {key}")
        plan["checks"][key] = dict(goal=goal.strip(), state="pending")
    plan["assumptions"].extend(args.assume)
    save(plan)
    print(f"Saved {len(plan['checks'])} checks to {PLAN}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("init", "add"):
        p = sub.add_parser(action)
        p.add_argument("--check", action="append", required=True, metavar="ID=GOAL")
        p.add_argument("--assume", action="append", default=[])
    from brief import PROFILES
    p = sub.add_parser("brief", help="Preview goals from a sanitized brief. Use --apply to initialize.")
    p.add_argument("text")
    p.add_argument("--profile", choices=["auto", *PROFILES], default="auto")
    p.add_argument("--tenancy", choices=["auto", "single", "shared"], default="auto")
    p.add_argument("--omit", action="append", default=[], metavar="ID")
    p.add_argument("--check", action="append", default=[], metavar="ID=GOAL")
    p.add_argument("--apply", action="store_true")
    sub.add_parser("status")
    sub.add_parser("report")
    p = sub.add_parser("checkpoint")
    p.add_argument("--summary", required=True)
    p.add_argument("--next", required=True)
    p.add_argument("--decision", action="append", default=[])
    sub.add_parser("resume").add_argument("--json", action="store_true")
    p = sub.add_parser("verify")
    p.add_argument("--reviewed", required=True, help="full snapshot after reviewing local checks")
    p.add_argument("--timeout", type=int, default=120)
    p.add_argument("ids", nargs="*")
    p = sub.add_parser("run")
    p.add_argument("--timeout", type=int, default=120)
    p.add_argument("id")
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if linked(STATE) or linked(PLAN):
        raise ValueError("Linked ledger paths are unsupported")
    if args.action in ("status", "resume") or (args.action == "brief" and not args.apply):
        return execute(args)
    with writer():
        return execute(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
        print(f"OneForge | {exc}", file=sys.stderr)
        sys.exit(2)
