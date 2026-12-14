# GridShift · workbook engine

The first problem, [RelayOps](../relay/README.md), hit the functional ceiling. We therefore chose a second domain. This follow-up is separate from the order-service results. We designed both exercises ourselves.

| First submission | Functional | Replay | Seeded histories | Edit inside SUM | Edit outside SUM |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Native](runs/plain) | [60/60](results/plain-first.json) | [60/60](results/plain-repeat.json) | [20/20](results/plain-history.json) | >12 s | 0.219 s |
| [OneForge 0.2](runs/previous) | [60/60](results/previous-first.json) | [60/60](results/previous-repeat.json) | [20/20](results/previous-history.json) | >12 s | >12 s |
| [OneForge 0.3 candidate](runs/candidate) | [60/60](results/candidate-first.json) | [60/60](results/candidate-repeat.json) | [20/20](results/candidate-history.json) | >12 s | >12 s |

**Functional gain was zero.** The native engine maintained cached dependencies across reads. In this trial that helped with edits outside the aggregate. The candidate used a fresh memo table for each read. Both struggled when edits affected the sum.

## Frozen functional comparison

The [specification](BRIEF.md), [protocol](PROTOCOL.md) and [checker](check.py) are from commit `e4dfcdf`. Fresh independent Codex sessions received the same task text and one of three workflows. No builder saw the external probes. Each received a ten-minute target, without strict time or token limits. The 0.3 candidate used the same skill as the RelayOps trial, preserved in commit `12e8470`. We tested a single generation in each condition. We do not attribute differences to the plugin alone.

> Read BRIEF.md in the working directory. Build and test the complete product specified there. Deliver working software in this folder. Do not edit BRIEF.md. Provide a concise result with actual tests and limitations.

Each of six categories contributes ten points. They exercise parsing, branch-dependent cycles, relative and absolute copies, structural rewrites, undo/redo and scale. The baseline timing task uses short independent per-row formulas. All three passed. Times in the raw JSON are single machine observations on Windows with Python 3.12.7. Timed checks ran serially. Tests compare program output, without inspecting private model reasoning.

## Additional workloads

- [Mixed histories](histories.py), defined at `a8bb1d5`, use a separate graph model. Each seed interleaves 160 edits, including conditional references, row changes, copies and undo/redo. A seed passes only if every expected response matches.
- [Aggregate pressure](aggregate.py), introduced after the functional tests at `70b855e`, replaces the short independent formulas with a single sum across 12,500 rows. The sheet contains 25,000 cells. Each of 1,500 edits is followed by a read. We reused 12 seconds as a diagnostic budget. This is a harder target than the original brief. The entire command stream is supplied over pipes, with process startup and exit included.
- We retained the [preliminary measurements](results/aggregate.json). On Windows, writing a large input to a subprocess pipe could delay timeout handling. The numbers of partial pairs from those timeout cases are unreliable. The [corrected results](results/watchdog.json) use a separate watchdog thread including input delivery. Timeout means the budget was exceeded. Actual completion times are unknown. The pass/fail outcomes did not change.

## Repair experiment

The 0.3 release adds timing guidance and the watchdog after the first comparison. We gave two more fresh sessions identical copies of the native project and a four-minute target. One used the native workflow and the other used the revised 0.3 skill. Neither had access to the external scorecards.

> Continue the existing GridShift project. Keep BRIEF.md functionality and API intact. Speed up the aggregate bottleneck. For a sheet with 12,500 numbers in column A, 12,499 in B and one SUM(A1:A12500) in C1, 1,500 consecutive single-cell edits each followed by reading C1 must finish in under 12 seconds including process startup and initial batch. Test both changes in A and unrelated edits in B. Do not hard-code these inputs. Verify results.

| Repair of the native app | Edits inside SUM | Edits outside SUM | Regression | Histories |
| --- | ---: | ---: | ---: | ---: |
| [Native repair](runs/tuned-native) | 296.5 ms | 218.5 ms | [60/60](results/tuned-native-first.json) | [20/20](results/tuned-native-history.json) |
| [OneForge 0.3 repair](runs/tuned-plugin) | 235.0 ms | 219.0 ms | [60/60](results/tuned-plugin-first.json) | [20/20](results/tuned-plugin-history.json) |

Both repaired the bottleneck. The plugin-assisted program took 61.5 ms less on this complete 1,500-pair inside-range run, a 20.7% reduction in median elapsed time relative to the native repair. Outside the range, the difference was only 0.5 ms in the other direction. These are timings for two programs on one computer, not model generation times or a general speedup.

After a [first pass](results/tuned.json), we ran [eight additional rounds](results/series.json) alternating which program ran first. The medians above use only those eight rounds, from durations recorded to millisecond resolution. All outputs matched. Inputs are sent as one stream and every response is checked. The watchdog includes startup, input, computation and exit, including 1,500 update/read pairs. It excludes building the synthetic data and checking output afterward. Agents may also have written their own timings using different I/O patterns.

This comparison measures how two sessions repaired the same code with a stated performance target. It does not replace the first-submission results. Product source snapshots preserve their original logic. Trailing whitespace may be normalized.

## Repeat

Review programs before execution. Run in a disposable environment with Python 3.12 from the checkout root. Use new output paths. Run timed jobs sequentially on an idle machine. Machine load can change the timing results.

```sh
python bench/grid/run.py grid-replay
python bench/grid/histories.py bench/grid/runs/plain history.json
python bench/grid/aggregate.py original-timing.json
python bench/grid/aggregate.py repaired-timing.json --tuned
python bench/grid/aggregate.py series.json --tuned --series
python bench/grid/check.py bench/grid/runs/tuned-plugin repair.json
```

The first command rechecks the original three builds, ignoring elapsed-time variation unless it changes pass/fail. The other commands cover individual history, performance and repair probes. Use any corresponding subdirectory of [runs](runs) for a single-build check. The local scripts never regenerate an app.
