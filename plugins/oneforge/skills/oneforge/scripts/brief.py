"""Translate a short brief into editable acceptance goals. Offline, deterministic."""
import re

PROFILES = {
    "crm": (
        r"(?<![a-z0-9_])crm(?![a-z0-9_])|客户关系|客户管理|销售管理",
        "Sales teams manage account relationships and priced opportunities.",
        {"accounts": "Create and revise a customer with a linked contact. Find it among unrelated records.",
         "pipeline": "Move a priced deal through the pipeline. Reconcile totals without double counting.",
         "followup": "Schedule a follow-up in the account history. Complete it and verify the due list."}),
    "stock": (
        r"\binventory\b|\bwarehouse\b|库存|进销存|仓库",
        "Track stock in discrete units without backorders.",
        {"movement": "Receive stock, issue some, and reconcile the quantity with its movement history.",
         "allocation": "Race two requests for the last unit. Confirm only one allocation commits."}),
    "booking": (
        r"\b(bookings?|reservations?|appointments?)\b|预约|预订|预定",
        "One resource serves one booking at a time.",
        {"calendar": "Book a slot, reschedule across a day boundary and confirm the old slot reopens.",
         "conflict": "Reject conflicting reservations, then cancel and rebook the released time."}),
    "support": (
        r"\b(helpdesk|help desk|ticketing)\b|工单|客服系统",
        "Customers submit tickets and agents resolve them.",
        {"queue": "Assign a new ticket and check both agents' queues after reassignment.",
         "thread": "Reply, close and reopen. Preserve history and keep internal notes private."}),
    "general": ("", "Choose one complete workflow as the first milestone.",
                {"journey": "Complete the primary task from a clean start and inspect the resulting output."})
}
SHARED = r"multi[ -]?tenan|多租户|多组织|多企业|多团队"
DEPLOY = r"production|commercial|上线|商用|商业使用|商业化|生产环境"


def draft(text, profile="auto", tenancy="auto", omit=(), extra=()):
    text = text.strip()
    if not text:
        raise ValueError("Provide a non-empty brief")
    if profile == "auto":
        profile = next(k for k, v in PROFILES.items() if re.search(v[0], text, re.I))
    shared = tenancy == "shared" or (tenancy == "auto" and bool(re.search(SHARED, text, re.I)))
    _, assumption, core = PROFILES[profile]
    assumptions = [assumption]
    goals = dict(core)
    goals["rejection"] = "Reject an invalid operation. Compare state and downstream effects before and after."
    if shared:
        assumptions.append("Workspace membership determines access. Verify using isolated synthetic identities.")
        goals.update(scope="Create records in two workspaces. Check visibility in listings, totals and direct reads.",
                     membership="Add a member with limited rights. Verify allowed actions, denied writes and revocation.")
    if shared or profile != "general":
        goals["recovery"] = "Restart against saved data and verify references and computed state."
    gates = []
    if re.search(DEPLOY, text, re.I):
        goals["restore"] = "Rehearse backup and restore into an empty local target and compare representative records."
        gates = ["Review identity, permissions, secrets and data retention for the actual host.",
                 "Confirm monitoring, incident ownership, rollback and recovery on the target infrastructure.",
                 "Review commercial obligations, capacity and real provider integrations with the operator."]
    for key in omit:
        if key not in goals:
            raise ValueError(f"Unknown default goal {key}")
        del goals[key]
    for spec in extra:
        key, sep, goal = spec.partition("=")
        if not sep or not goal.strip() or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", key) or key in goals:
            raise ValueError("Use a unique lowercase id=goal. Omit a default before replacing it.")
        goals[key] = goal.strip()
    if not goals:
        raise ValueError("Keep at least one goal")
    return dict(version=1, profile=profile, assumptions=assumptions, external_review=gates,
                checks={k: dict(goal=v, state="pending") for k, v in goals.items()})
