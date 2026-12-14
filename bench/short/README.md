# Eight paired CLI tasks • GPT-6.2 Sol

**No consistent advantage on small tasks.** All 16 programs passed every hidden input. OneForge led by a single detection on the preselected simple faults. It trailed by two on a separate set of more realistic rule changes. Each difference came from one pair.

| Task | Outputs without / with (11) | Simple faults without / with (5) | Rule changes without / with (4) |
| --- | ---: | ---: | ---: |
| Split a bill | 11 / 11 | 5 / 5 | 4 / 4 |
| Combine bookings | 11 / 11 | 5 / 5 | 4 / 4 |
| Checkout and tax | 11 / 11 | 5 / 5 | 4 / 2 |
| FIFO stock | 11 / 11 | 4 / 5 | 4 / 4 |
| Timetable | 11 / 11 | 5 / 5 | 4 / 4 |
| Dense ranking | 11 / 11 | 5 / 5 | 3 / 3 |
| Cache expiry | 11 / 11 | 5 / 5 | 4 / 4 |
| Balance reconciliation | 11 / 11 | 5 / 5 | 4 / 4 |
| Totals | 88 / 88 | 39 / 40 | 31 / 29 |
| OneForge wins / ties / losses | 0 / 8 / 0 | 1 / 7 / 0 | 0 / 7 / 1 |
| Full marks without / with | 8 / 8 | 7 / 8 | 7 / 6 |
| Difference in percentage points | 0 | +2.5 | −6.25 |

## Design and interpretation

[Protocol](PROTOCOL.md), [requests](requests.json) and [oracle](oracle.py) were frozen in commit 26e58e1 before the first run. The evaluation used fresh, non-forked GPT-6.2 Sol agents on low reasoning effort. A is plain and B uses the installed OneForge 0.4.0 skill. Version 0.4.1 has the same skill files. Each task supplied a complete input and output contract, including a request to deliver subprocess tests. This tests small utility programs under a controlled interface, not autonomous product scoping. There was no follow-up or evaluator repair. Each pair received the same problem. We ran all pairs once. Hidden cases were kept outside the assigned folders.

The first two measurements show substantial ceiling effects. The missed FIFO trigger required a sale larger than any single purchase lot. The unassisted tests never activated it. This is a coverage observation. The submitted FIFO program itself handled the hidden inputs.

**Exploratory follow-up.** After seeing saturation, we wrote [four alternate rules per task](rules.py). Each changes a specific behavior. For example, cache hits incorrectly renew the expiry, or a sale consumes the newest inventory first. Each alternative has a concrete witness. We verified that every changed rule differs from the expected output on its witness and that both original programs answer each witness correctly. The suites then ran unchanged against the altered behavior. A failure counted only when the behavior actually changed. All clean baselines passed.

- Both ranking suites missed alphabetical order in place of first appearance for tied scores. Try equal scores with IDs z then a.
- The assisted checkout suite missed skipping the price sort and rounding a half cent to even. Try prices 1, 2, 4 and no coupon, then a single 60-cent item with no coupon.
- These are **deliberately introduced** faults, not defects we observed in the unmodified applications.

These eight pairs are a small convenience sample of related Python tasks. Multiple cases on one submission are correlated. The same evaluator designed the tasks and graded outputs. There is no estimate of real-world accuracy, cost or speed. More inputs alone do not solve saturation. A stronger next design would repeat different tasks that start with incomplete requirements or an existing codebase and measure regressions after a requested change.

## Replay

The [submissions](submissions) include the original app.py and check.py files. The local agent ledger is excluded. [Raw results](results.json) list failed case numbers, baseline exit codes, activated mutations, detections and harness errors. For the diagnostic, rule0 through rule3 follow the order in rules.py. All 16 suites passed both unwrapped and forwarding baselines.

Run from this folder with Python 3.10+ after reviewing the submitted code. Use a disposable environment. The grader executes the included programs with local process permissions. It uses no model or external service. The diagnostic also repeats the original output checks.

```powershell
$folders = (Get-ChildItem submissions -Directory).FullName
python grade.py $folders
python grade.py --rules $folders
```

For a POSIX shell, use `python3 grade.py submissions/*` and `python3 grade.py --rules submissions/*`.
