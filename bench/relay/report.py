"""Build a self-contained HTML view of the published scorecards."""
from pathlib import Path
import json
from statistics import median
from html import escape

HERE=Path(__file__).resolve().parent
dest=HERE.parents[1]/"dist"
dest.mkdir(exist_ok=True)
names=["plain","previous","candidate"]
labels=["Native","OneForge 0.2","OneForge 0.3"]
groups=["Tenant isolation","Input contracts","Idempotent retries","Stock allocation","Fulfillment","Money & refunds",
        "Expiry","Event delivery","Concurrent writes","Seeded histories"]


def load(tag):
    return [json.loads((HERE/"results"/f"{name}-{tag}.json").read_bytes()) for name in names]


first,repeat,bulk=map(load,["first","repeat","scale"])
def workbook(tag):
    return [json.loads((HERE.parent/"grid"/"results"/f"{name}-{tag}.json").read_bytes()) for name in names]


stories=workbook("history")
history_scores=[{f"Seed {i}":str(i) not in item["failures"] for i in range(20)} for item in stories]
book=workbook("first")
rerun=workbook("repeat")
faults=json.loads((HERE/"results/faults.json").read_bytes())
found=[{k:v=="detected" for k,v in faults[n].items() if k!="clean"} for n in names]
assert all(len(g)==12 for g in found)
cards=[]
for i in range(3):
    a=book[i]["passed"]
    cards.append(f"""<section><small>{labels[i]}</small><h2>{a}<span> / 60</span></h2>
        <meter min="0" max="60" value="{a}"></meter>
        <p>Grid replay <strong>{rerun[i]['passed']}/60</strong></p>
        <p>Histories <strong>{stories[i]["passed"]}/20</strong></p>
        <p>RelayOps <strong>{first[i]['passed']}/100</strong></p>
        <p>Volume <strong>{bulk[i]['passed']}/10</strong></p>
        <p>Faults found <strong>{sum(found[i].values())}/12</strong></p></section>""")


def panel(title,sets,total=10):
    keys=list(dict.fromkeys(k for group in sets for k in group))
    rows=[]
    for key in keys:
        values=[group.get(key) for group in sets]
        cells="".join('<td class="pass">Pass</td>' if v is True else '<td class="fail">Fail</td>'
                      if v is False else '<td>—</td>' for v in values)
        rows.append(f'<tr class="{"green" if all(values) else "review"}"><th scope="row">{escape(key)}</th>{cells}</tr>')
    sums="".join(f'<b>{sum(group.values())}/{total}</b>' for group in sets)
    return f"""<details><summary><span>{escape(title)}</span>{sums}</summary>
        <table><thead><tr><th>Check</th><th>Native</th><th>0.2</th><th>0.3</th></tr></thead>
        <tbody>{''.join(rows)}</tbody></table></details>"""


def board(title,results,headers=groups):
    panels=[panel(group,[r["checks"][key] for r in results])
            for group,key in zip(headers,results[0]["checks"])]
    return f'<h3>{title}</h3>'+''.join(panels)


def timing_table():
    root=HERE.parent/"grid"/"results"
    initial=json.loads((root/"watchdog.json").read_bytes())
    series=json.loads((root/"series.json").read_bytes())
    tuned={}
    for key in ["tuned-native","tuned-plugin"]:
        tuned[key]={}
        for field in ("inside","outside"):
            measurements=[r[key][field] for r in series]
            assert len(measurements)==8 and all(m["status"]=="pass" for m in measurements)
            tuned[key][field]=dict(status="pass",seconds=median(m["seconds"] for m in measurements))
    labels=["Native","0.2","0.3 candidate","Native repair","0.3 repair"]
    rows=[]
    for label,key in zip(labels,names+["tuned-native","tuned-plugin"]):
        record={**initial,**tuned}[key]
        def cell(x):
            if x["status"]=="pass":
                return f'<td class="pass">{1000*x["seconds"]:.1f} ms</td>'
            return '<td class="fail">'+escape(x["status"])+'</td>'
        rows.append(f'<tr><th>{label}</th>{cell(record["inside"])}{cell(record["outside"])}</tr>')
    return ('<table><thead><tr><th>Build</th><th>Inside</th><th>Outside</th></tr></thead><tbody>'
            +''.join(rows)+'</tbody></table>')


page="""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline'">
<title>OneForge · Trial results</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f6f0;color:#13342e;font:16px/1.5 system-ui,sans-serif}
main{max-width:940px;margin:auto;padding:36px 4%}header,nav,section p{display:flex;justify-content:space-between;align-items:center}
header{font-size:20px;font-weight:800;letter-spacing:-.7px}small,b,button,.scale{font:600 13px/1.4 ui-monospace,monospace;letter-spacing:.015em}
h1{font-size:clamp(33px,6vw,55px);line-height:1.05;letter-spacing:-.045em;margin:34px 0 12px}
p{margin:6px 0 15px}footer{margin:32px 0;font-size:14px;color:#42645a}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:28px 0}
section{border-radius:15px;background:white;padding:22px;border:1px solid #e1e7e0}
section:last-child{color:#f4fff7;background:#0b3d33}h2{font-size:45px;line-height:1;margin:23px 0 8px;font-variant-numeric:tabular-nums}
h2 span{font-size:16px;font-weight:400;opacity:.75}section p{margin:8px 0 0;font-size:14px}
meter{width:100%;height:12px;margin-bottom:10px}meter::-webkit-meter-optimum-value{background:#329271}section:last-child meter::-webkit-meter-optimum-value{background:#bcf5a4}
nav{flex-wrap:wrap;gap:12px}button{background:#113d35;color:white;border:0;border-radius:20px;padding:10px 16px;cursor:pointer}
.scale,summary{display:grid;grid-template-columns:minmax(0,1fr) repeat(3,15%);align-items:center;text-align:center;gap:6px}
.scale{color:#43655f;margin:20px 0 0;padding:0 14px}summary{padding:14px;cursor:pointer;list-style:none}
summary span{text-align:left;font-weight:600}summary span:before{content:"+ ";color:#198261}details[open] summary span:before{content:"− "}
details{background:white;border-bottom:1px solid #e0e6e4}details[open]{box-shadow:inset 3px 0 #18835f}
table{width:100%;table-layout:fixed;font-size:13px;text-align:center;border-spacing:0}th,td{padding:7px 3px;overflow-wrap:anywhere}
th:first-child{width:52%;text-align:left;padding-left:18px;font-weight:500}tr:nth-child(odd){background:#f6f9f7}
.pass{color:#166548}.fail{color:#a93418;background:#ffebe1;font-weight:700}body.filtered tr.green{display:none}main>table{background:white;border-radius:10px;overflow:hidden}main>table th:first-child{width:44%}
h3{margin:24px 0 10px}a{color:#056446}footer{border-top:1px solid #bfd3c9;padding-top:12px}
@media(max-width:600px){main{padding:20px 3%}.grid{gap:4px}section{padding:12px 6px}section p,small,.scale,b{font-size:11px}
h2{font-size:30px}h2 span{display:none}summary{font-size:13px;padding:12px 7px}.scale{padding:0 7px}section p{display:block}strong{display:block}}
</style><main><header>◩ OneForge <small>TRIALS / 0.3.0</small></header>
<h1>Two projects, three workflows</h1>"""
page+=f"""<p><strong>GridShift · 60 checks</strong> on a spreadsheet engine. One independent build per workflow per task. The initial 0.3 workflow was tested before adding performance guidance for the repair trial. Each score below is a separate measure.</p>
<div class="grid">{''.join(cards)}</div>
<h3>Full-column recalculation · 12 second budget</h3>
<p>1,500 edits and reads on a 25,000-cell sheet. Each edit falls inside or outside the sum. Both repair sessions started from the native code.</p>
{timing_table()}
<p>Repair rows show medians of eight alternating rounds. Both repairs passed all 60 functional checks and 20 histories. The plugin-assisted repair took 20.7% less time on inside edits. The outside difference was 0.5 ms.</p>
<nav style="margin-top:26px"><strong>Inspect each group</strong><button type="button" aria-pressed="false">Show failures only</button></nav>
<div class="scale"><span></span><span>Native</span><span>0.2</span><span>0.3</span></div>
{board("GridShift · first run",book,["Expressions","Dependency graph","Copy","Structural edits","Undo and redo","Depth and scale"])}
{board("GridShift · replay",rerun,["Expressions","Dependency graph","Copy","Structural edits","Undo and redo","Depth and scale"])}
<h3>GridShift · mixed history diagnostic</h3>
{panel("Edit sequences",history_scores,20)}
{board("RelayOps · first run",first)}
{board("RelayOps · replay",repeat)}
<h3>Volume · separate diagnostic</h3>{panel("Large batches and parallel delivery",[r["checks"] for r in bulk])}
<h3>Exploratory · generated tests</h3>
<p>Does each app’s own test suite fail when a response field is wrong? Pass means the suite caught the defect. Fail includes untested paths.</p>
{panel("Faults found",found,12)}
<footer><p>Each primary group carries ten points. A missing result earns zero. A replay measures repeatability of these builds, not the likelihood that another generation succeeds. Volume, histories and fault detection are separate from primary scores.</p>
<a href="https://github.com/flew20001/oneforge/tree/v0.3.0/bench/relay">RelayOps results ↗</a> · <a href="https://github.com/flew20001/oneforge/tree/v0.3.0/bench/grid">GridShift results ↗</a></footer></main>"""
page+="""<script>const btn=document.querySelector('button');btn.onclick=()=>{
const on=document.body.classList.toggle('filtered');btn.setAttribute('aria-pressed',String(on));
btn.textContent=on?'Show all checks':'Show failures only';
document.querySelectorAll('details').forEach(d=>d.open=on&&!!d.querySelector('tr.review'))
}</script></html>"""
(dest/"oneforge-trial-0.3.0.html").write_text(page,encoding="utf8",newline="\n")
