# GridShift

GridShift is a single-process, in-memory workbook for Python 3.12. It uses only
the standard library. Start it in this directory with `python app.py`. Send
one UTF-8 JSON array per line. The service flushes one JSON response per line.
Send EOF to exit. A new process always starts with an empty workbook.

## Try it

Paste these lines into the running process.

```jsonl
["sheet","Plan"]
["batch","Plan",{"C1":"=A1*B1","A1":12,"B1":3,"A2":5,"B2":2}]
["copy","Plan","C1","C1","Plan","C2"]
["set","Plan","D1","=SUM(C1:C2)"]
["get","Plan","D1"]
["insert","Plan","row",2,1]
["raw","Plan","D1"]
["undo"]
["raw","Plan","D1"]
```

The responses, in order, are below.

```jsonl
true
true
true
true
46
true
"=SUM(C1:C3)"
true
"=SUM(C1:C2)"
```

## Commands

| Array elements in order | Effect |
| --- | --- |
| `"sheet", name` | Create a sheet with a case-sensitive name of ASCII letters. |
| `"set", name, address, input` | Store a number, text, or formula. A JSON null clears the cell. |
| `"batch", name, object` | Atomically write a mapping of addresses to inputs. |
| `"get", name, address` | Evaluate the cell. A blank yields null. |
| `"raw", name, address` | Read the stored input, including any rewritten formula. |
| `"copy", source, first, last, destination, anchor` | Copy a rectangle including blanks, with anchor as the new top left. |
| `"rename", name, newName` | Rename a sheet and its explicit references. |
| `"insert", name, axis, start, count` | Insert before the one-based index on axis `"row"` or `"col"`. |
| `"delete", name, axis, start, count` | Remove a contiguous span starting at the index. |
| `"undo"`, `"redo"` | Reverse or replay one mutation. The last 64 mutations are retained. |

Mutations return true. Invalid requests and unavailable undo or redo return
false without changing the workbook or its history. A successful new edit
clears redo. Addresses run from A1 through ZZZ1000000. Rectangles are
inclusive and run top left to bottom right.

## Formulas

Start with `=`. Reference another sheet with `Data!B3`. During copy,
`$B3` fixes the column, `B$3` fixes the row, and `$B$3` fixes both.
Insertions and deletions also update fixed references. Deleted references
and out-of-grid translations become `#REF!`. A copy that makes mixed
absolute and relative endpoints cross also produces `#REF!` because
ranges must be ascending.

- Arithmetic supports parentheses, power, unary signs, multiplication,
  division, addition and subtraction. Power associates right. Use `&`
  for concatenation and `=`, `<>`, `<`, `<=`, `>`, `>=` for comparisons.
- Double quotes delimit text. Double an embedded quote to escape it.
- `SUM`, `COUNT`, `MIN`, `MAX` and `AVERAGE` accept expressions and ranges,
  as in `=SUM(Data!A1:B8,C2*2)`. Only numbers contribute.
- `IF` and `IFERROR` are lazy. For example, `=IFERROR(A1/B1,0)` handles
  a zero denominator. An active cycle propagates `#CYCLE!` even through
  `IFERROR`. Internal errors are distinct from strings with identical spelling.

Calculations use Python integers and floating point within finite double
range. Numeric overflow and non-real powers produce `#VALUE!`. Blanks
behave as zero in arithmetic and empty text during concatenation.
Mixed text and numeric comparisons yield `#VALUE!`.

## Implementation and verification

`formula.py` parses expressions with explicit stacks and keeps reference
spans for edits. `workbook.py` drives suspended evaluators using a cell
stack, caches results and invalidates dependents through reverse edges.
Only selected branches contribute edges. Small ranges track each location.
Large ranges watch their rectangle for additions. Single-range aggregates
over literals share up to 16 ordered numeric lists. Local writes update
affected lists and maintain exact integer totals. Floating-point sums
are recomputed in row-major order to avoid drift. Ranges with formulas
use the ordinary dependency graph for indirect edits and cycles. Many active large ranges can increase edit cost.
Local writes store before/after deltas. Structural operations can rebuild
the sparse maps and invalidate all results. History memory grows with the
size of those maps and the number of structural changes retained.

Run `python -m unittest -v` for the correctness suite. Run `python benchmark.py`
for a timed subprocess check. It loads 5,000 sparse rows of five cells each,
performs 1,500 synchronous update/read pairs, checks the answers, and exits
with failure if total elapsed time including startup reaches 12 seconds.

Run `python checks/aggregate.py` to verify two fresh 25,000-cell processes.
Each performs 1,500 synchronous edits and reads of a sum over 12,500 cells.
One edits the summed column and the other edits a neighboring column. Each
run checks every answer and enforces its own 12-second budget.
