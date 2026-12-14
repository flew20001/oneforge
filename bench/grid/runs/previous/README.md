# GridShift

Run `python app.py` from this folder with Python 3.12. No packages, network or configuration are required. Each process begins with an empty workbook. Send one UTF-8 JSON array per line and read one flushed JSON result per line. EOF ends the session and discards the workbook.

## Try a planning change

Paste these lines after launch.

```jsonl
["sheet","Plan"]
["batch","Plan",{"B1":"=SUM(A1:A2)","A1":30,"A2":12}]
["get","Plan","B1"]
["insert","Plan","row",2,1]
["raw","Plan","B1"]
["set","Plan","A2",8]
["get","Plan","B1"]
["undo"]
["get","Plan","B1"]
```

Expected output, in order

```jsonl
true
true
42
true
"=SUM(A1:A3)"
true
50
true
42
```

## Command guide

| Request | Effect |
| --- | --- |
| `["sheet","Data"]` | Create a sheet with a unique, case-sensitive name made of ASCII letters. |
| `["set","Data","A1",5]` | Write a number, text or formula. Use JSON null to clear. |
| `["batch","Data",{"A1":7,"A2":"=A1*2"}]` | Commit all cells together. Forward references work. |
| `["get","Data","A2"]` / `["raw","Data","A2"]` | Read the calculated result or original input with current reference rewrites. Blanks return null. |
| `["copy","Data","A1","B3","Plan","C4"]` | Copy the entire rectangle including blanks. Overlapping copies read the original cells. |
| `["rename","Data","Sales"]` | Rename and update explicit formula references across all sheets. |
| `["insert","Sales","row",3,2]` | Insert before row 3. Use `col` to edit columns. |
| `["delete","Sales","col",2,1]` | Remove column B. Deleted references yield `#REF!`. |
| `["undo"]` / `["redo"]` | Step backward or forward. The session retains 64 recent edits. A fresh edit discards redo. |

Writes succeed with `true`. Invalid requests and unavailable history steps return `false` and leave data and history intact. A comparison may also evaluate to `false`. Use `raw` to inspect the formula.

## Formula examples and limits

- `=IF(A1>0,Data!$B1/A1,0)` reads only the chosen branch. `=IFERROR(1/A1,0)` handles ordinary errors. A cycle returns `#CYCLE!` through every active dependent.
- `=AVERAGE(A1:B9,3)` accepts ranges and scalar expressions. SUM, MIN, MAX and COUNT follow the same argument syntax. Function names ignore case. Strings use doubled quotes. The operators and precedence are listed in [BRIEF.md](BRIEF.md).
- Use uppercase addresses from A1 through ZZZ1000000. A dollar sign fixes a coordinate during copy. Structural edits update even fixed coordinates. A copy that shifts an endpoint outside the grid replaces the reference with `#REF!`.
- Numeric evaluation uses Python integers and floating point. Non-real results, non-finite results and arithmetic results exceeding 14,280 integer bits return `#VALUE!`. Mixed text and numeric comparisons also return `#VALUE!`. Blank conditions are false.
- A read evaluates only its active dependencies using an explicit stack. Subsequent reads reuse results until any mutation. Local edits store changed cells only. Structural edits can scan and retain full sheet maps, so large histories of structural changes need more memory. There is no persistence.

## Repeat the checks

Run each command from the project directory. The checks launch fresh subprocesses and assert actual pipe responses. They do not require a running server.

```text
python checks/protocol.py
python checks/formulas.py
python checks/structure.py
python checks/scale.py
```

The timed segment includes process startup, a sparse 25,000-cell batch and 1,500 write/read pairs. Its limit is 12 seconds. The same process then exercises a 9,000-formula chain, cycle recovery and a shared dependency graph.
