# GridShift

Run from this directory with Python 3.12. No extra packages or services are required.

```sh
python app.py
```

The process starts with an empty workbook. Send one UTF-8 JSON array per line. Each line produces one flushed JSON value. Use the same process for the entire session. Closing stdin ends the session and discards the workbook.

## Example session

Paste these lines into the running process.

```jsonl
["sheet","Plan"]
["sheet","Review"]
["batch","Plan",{"A1":4,"A2":9,"B1":"=SUM(A1:A2)"}]
["set","Review","A1","=Plan!B1*2"]
["get","Review","A1"]
["insert","Plan","row",2,1]
["raw","Plan","B1"]
["set","Plan","A2",1]
["get","Review","A1"]
["undo"]
["get","Review","A1"]
["redo"]
["get","Review","A1"]
```

Expected output, one response per request.

```jsonl
true
true
true
true
26
true
"=SUM(A1:A3)"
true
28
true
26
true
28
```

## Commands

Each row lists the array elements in order. For the precise formula and editing contract, see [BRIEF.md](BRIEF.md).

| Command | Remaining elements | Result |
|---|---|---|
| `sheet` | name | Create an empty sheet |
| `set` | sheet, address, value | Write a number, string, formula or null to clear |
| `batch` | sheet, object mapping addresses to values | Commit all writes together |
| `get` / `raw` | sheet, address | Evaluated result / current input including rewrites |
| `copy` | source sheet, first, last, destination sheet, top left | Copy an inclusive rectangle including blanks |
| `rename` | old name, new name | Update explicit sheet references |
| `insert` / `delete` | sheet, `row` or `col`, one-based position, count | Move cells and adjust all affected references |
| `undo` / `redo` | none | Revert or replay a committed change |

Successful edits return `true`. Invalid requests and empty undo or redo return `false`. An evaluated comparison can also return `false`. Empty cells read as `null`. Formula errors appear as strings over the wire. The evaluator keeps errors distinct from text internally.

Sheet names use case-sensitive ASCII letters. Addresses run from A1 through ZZZ1000000. Formulas start with `=`. Inside formulas, use `Plan!$B2` to fix a column for copying or `B$2` to fix a row. Enter ascending ranges with one optional sheet prefix. Mixed absolute endpoints can cross during copy. In that case the rewritten text keeps their order and evaluation uses the enclosing rectangle.

## Running the checks

Run each command from the project root. The scripts launch fresh instances of the service through local pipes and fail on a wrong response. No files are needed for workbook data.

```sh
python checks/flow.py
python checks/guard.py
python checks/edit.py
python checks/scale.py
```

The checks exercise expressions, lazy cycles, recovery, atomic rejection, history, cross-sheet rewrites, overlapping copies and 168 structural edit scenarios. The scale check prints elapsed time for startup, loading 25,000 cells and 1,500 edit/read pairs, with a 12-second threshold. It also exercises a 10,000-formula chain and shared dependency paths.

## Implementation and bounds

- `app.py` stages edits before committing them. It keeps the latest 128 mutations. Local writes record changes to affected keys only. Structural edits scan the workbook and retain prior sheet mappings for undo, so many large structural edits can consume significant memory.
- `formulas.py` parses a restricted expression language and records source spans so edits preserve original spelling and spacing. Individual expressions with extreme syntactic nesting can reach Python's parser recursion budget and are rejected. The process leaves recursion settings unchanged.
- `calculation.py` uses an explicit stack across formula dependencies, evaluating shared cells once per read. A later read recalculates its active dependencies. Large sparse ranges can require scanning occupied cells on the referenced sheet.
- Numeric operations use Python integers and binary floating point. Non-real, non-finite and excessively large computed results return `#VALUE!`. Arithmetic converts booleans to 1 or 0. Aggregates ignore booleans. Concatenation renders them as `TRUE` or `FALSE`. Blank, zero, false and empty text select the false branch of `IF`.
