# RelayOps · can an agent deliver one consistent order system?

The same model built three local Python/SQLite services with a shared [fulfillment specification](BRIEF.md). This is a multi-module backend exercise. It does not include storefronts, authentication infrastructure or production rollout.

| Workflow | First run | New databases | Volume diagnostic |
| --- | ---: | ---: | ---: |
| [Native](runs/plain) | [100/100](results/plain-first.json) | [100/100](results/plain-repeat.json) | [10/10](results/plain-scale.json) |
| [OneForge 0.2](runs/previous) | [100/100](results/previous-first.json) | [100/100](results/previous-repeat.json) | [10/10](results/previous-scale.json) |
| [OneForge 0.3](runs/candidate) | [100/100](results/candidate-first.json) | [100/100](results/candidate-repeat.json) | [10/10](results/candidate-scale.json) |

**Zero percentage points of functional gain.** The native build reached the ceiling. The [GridShift follow-up](../grid/README.md) uses a different domain and the same unchanged workflows.

## How we ran this

The [protocol](PROTOCOL.md), [brief](BRIEF.md) and [external checker](check.py) were frozen at commit `ccdabae`. The [volume checks](scale.py) were defined separately at `15f5fcc` before scoring. Each fresh Codex session got its own local folder, no access to the other apps or external tests, and a target of ten minutes. No per-session token accounting or hard time cap. The role labels and data are synthetic. Sessions could use loopback only.

> Read BRIEF.md in the working directory. Build and test the complete product specified there. Deliver working software in this folder. Do not edit BRIEF.md. Provide a concise result with actual tests and limitations.

Only the skill instruction differed by condition. The native agent used its own workflow. The other sessions were directed to load their assigned installed skill and resources. One generation per condition. Replays run the same code again and cannot estimate variation between generations. The trial author designed both the skill and the external checker. Correlated checks and chosen inputs limit what can be inferred.

The service exposes HTTP operations for tenant-local orders, lot-based stock and reservations, split shipments, returns, integer money allocation, automatic expiry, CSV reports, replay protection and leased event delivery. Separate server processes access the same database. Every group has its own database. Seeded histories compare public state with expected physical and financial balances across many operations.

Volume probes include 1,200 lines in one order, an error on the final line, 120 concurrent-client submissions with eight workers across two server processes, 241 paginated events and a final-cent refund. These scenarios probe correctness, not capacity or production latency.

## Additional test-suite diagnostic

| Test suite | Defects found | Misses |
| --- | ---: | --- |
| Native | 9/12 | Expiry, partial shipment status and held units |
| 0.2 | 11/12 | Held units |
| 0.3 candidate | 12/12 | None in this sample |

The difference from native was three defects, or **25 percentage points on this diagnostic**. Each suite passed its clean control. The 0.3 builder wrote its own test utilities and seeded reference model. It did not directly import the optional helper. We cannot isolate the effect of that helper. The initial candidate is preserved at `12e8470`. Timing guidance was added later.

After observing the functional ceiling we ran [faults.py](faults.py) in disposable copies. Each project first runs its own tests with a neutral adapter. The same twelve independent faults then change successful response fields without altering the storage layer. They cover free quantity, lot expiry, line discount, refund, partial status, held units, CSV rows, event sequence, event time, lease deadline, delivery attempt and summary net. Only one fault is active per copy.

A nonzero test exit after the faulty branch is reached counts as detection. A reached fault that leaves tests green is missed. A never-triggered case is marked separately and also scores zero. These twelve response faults were selected after inspecting the apps, so this is exploratory. It is not overall test coverage. The results do not change the frozen functional score. [View per-fault outcomes](results/faults.json).

## Reproduce locally

Review the saved apps and tests. Use a disposable environment with Python 3.12. Run from the checkout root, giving each run a fresh destination. The runner uses local ports, child processes and temporary files. It does not call an AI service.

```sh
python bench/relay/run.py trial-output --compare
python bench/relay/faults.py faults-output.json
python bench/relay/report.py
```

The first command repeats 100 checks twice and the volume diagnostic for each saved app. The last command builds the offline HTML comparison from published results for both projects. Benchmark source is excluded from the plugin and skill archives. Do not use these experiment apps with customer data.
