# Picking acceptance checks

Choose the failure that would most damage the user's outcome. Convert it into an observable example before choosing implementation details.

| Surface | Exercise | Observe independently |
| --- | --- | --- |
| Workflow | Submit, retry, undo, then repeat the action | Correct state after each step, including unchanged unrelated records |
| Time or quantity | Exact boundary, overlap, invalid range, adjacent operations | Stated inclusivity, units, conservation of totals |
| Persistence | Stop the process, start a clean process, load a previous record | Same identity and values. A failed write leaves readable data |
| File conversion | Real file with quotes, Unicode, missing columns and duplicate rows | Parse output separately. Compare exact row counts and values |
| Web app | Load an empty account on a narrow screen, submit by keyboard, refresh | Visible result, actionable error and no clipped controls |
| Multiple users | Two synthetic users with separate records | Only the intended records are visible and editable |
| External integration | Local stub for success, timeout and repeated notification | No duplicate effect. Clearly label live integration as untested |

Prefer real processes, real local storage and a fresh temp directory. Keep external systems out of tests unless explicitly authorized. For a follow-up edit, preserve a regression check for the old behavior and add a check for the change.
