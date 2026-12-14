"""Render an offline report inside the local ledger."""
from html import escape
from datetime import datetime, timezone
from pathlib import Path
import os
import tempfile
from session import state_of


def render(plan, current):
    rows = []
    passed = 0
    for key, item in plan["checks"].items():
        state = state_of(item, current)
        passed += state == "pass"
        style = "ok" if state == "pass" else "waiting" if state in ("pending","stale") else "bad"
        seconds = f"{item['seconds']} s" if "seconds" in item else "—"
        rows.append(f"""<article><div><small>{escape(key)}</small>
            <h2>{escape(item['goal'])}</h2></div>
            <span>{escape(str(seconds))}</span><b class="{style}">{escape(state.upper())}</b></article>""")
    total = len(rows)
    notes = "".join(f"<li>{escape(value)}</li>" for value in plan["assumptions"])
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d · %H:%M UTC")
    message = "All listed checks passed" if passed == total else "Review unfinished checks"
    handoff = ""
    if point := plan.get("checkpoint"):
        choices = "".join(f"<li>{escape(d)}</li>" for d in point["decisions"])
        flag = " · SOURCE CHANGED" if point["hash"] != current else ""
        handoff = f"""<aside class="handoff"><small>HANDOFF{flag}</small>
            <h2>{escape(point['summary'])}</h2>
            {f'<ul>{choices}</ul>' if choices else ''}
            <div><small>NEXT</small> {escape(point['next'])}</div></aside>"""
    external = "".join(f"<li>{escape(x)}</li>" for x in plan.get("external_review", []))
    if external:
        handoff += f"<aside><h2>Before deployment · outside local checks</h2><ul>{external}</ul></aside>"
    page = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>OneForge · Delivery report</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f3f5ef;color:#132e29;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:880px;margin:auto;padding:40px 5%}}header,footer,section,article{{display:flex;gap:16px;align-items:center;justify-content:space-between}}
header{{font-size:22px;font-weight:800;letter-spacing:-1px}}small,span,b,footer{{font:12px/1.4 ui-monospace,monospace;letter-spacing:.03em}}
section{{margin:28px 0 18px;background:#103630;color:white;padding:32px;border-radius:18px}}
h1{{font-size:clamp(22px,4vw,36px);line-height:1.15;margin:10px 0}}strong{{font-size:44px;color:#bbf7ab}}
article{{background:white;border-bottom:1px solid #dee5df;padding:18px 22px}}article div{{flex:1;min-width:0;overflow-wrap:anywhere}}
h2{{font-size:16px;margin:3px 0;font-weight:600}}article small,span,footer{{color:#45655a}}b{{text-align:center;min-width:82px;padding:6px;border-radius:6px}}
.ok{{background:#d8f9da;color:#11512e}}.waiting{{background:#fff1c5;color:#744d00}}.bad{{background:#ffe1dc;color:#922c17}}
aside{{margin:24px 0;overflow-wrap:anywhere}}.handoff{{background:#e2ede6;color:#153d32;padding:20px 22px;border-radius:14px}}.handoff h2{{font-size:19px;margin:8px 0}}.handoff small{{color:#166458}}.handoff div{{padding-top:12px;border-top:1px solid #b6d1c4}}footer{{border-top:1px solid #bed0c3;padding:18px 0}}@media(max-width:520px){{span{{display:none}}section,header,footer{{align-items:start;flex-direction:column}}article{{padding:12px}}}}
</style><main><header>◩ OneForge <small>DELIVERY REPORT / {now}</small></header>
<section><div><small>LOCAL ACCEPTANCE</small><h1>{message}</h1></div><strong>{passed}/{total}</strong></section>
{handoff}{''.join(rows)}<aside>{'<h2>Assumptions</h2><ul>'+notes+'</ul>' if notes else ''}</aside>
<footer>Snapshot {current[:12]}<div>Point-in-time report. Recheck after edits.</div></footer></main></html>"""
    target = Path(".oneforge/report.html")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=target.parent, delete=False) as f:
        f.write(page)
    os.replace(f.name, target)
    print(target)
    return int(passed != total)
