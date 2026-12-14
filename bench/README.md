# OneForge 0.1 pilot · December 2026

[Read the 0.2 web app and handoff trial](web/README.md).

**Both initial builds passed all 51 functional checks across two tasks.** We found a missed data-loss case outside that suite. The first OneForge booking implementation could delete a row belonging to an unrelated database with a similarly named table. That case now informs the pre-delivery review.

| Room booking | Functional · 32 | Storage · 4 (post hoc) |
| --- | ---: | ---: |
| Plain, one brief | 32 | 2 |
| Draft skill, one brief | 32 | 1 |
| Plain, after follow-up | 32 | 3 |
| Draft skill, after follow-up | 32 | 4 |
| Revised skill, fresh one-brief rerun | 32 | 4 |

| CSV merge | Functional · 19 |
| --- | ---: |
| Plain, one brief | 19 |
| Draft skill, one brief | 19 |

## Method

Separate Codex sessions with the same inherited model, isolated folders, the same user brief, offline Python standard library, and the same requested time budget per pair. Each skill session was explicitly directed to load the installed skill from an isolated Codex plugin cache. Baselines had no skill. The first two room sessions then received the same follow-up in their respective existing conversations. Windows, Python 3.12.7. Each condition is a single generation. Timings and token costs were not controlled or scored.

An external script tested each resulting CLI in disposable directories. The functional tests were written separately from the builders during the experiment. They include chosen interpretations, such as allowing adjacent slots and rejecting conflicting latest rows. The four storage probes were added after reviewing follow-up changes. They cover a foreign record, unrelated schema, broken file and reading a missing store without creating it. They count policies, not equally severe incidents.

We added the fresh review section and HTML reporting to the draft skill, then reran the **same** room task in a new session. This is a regression result on a known task. No new holdout task was used for the revision. These results cannot establish general superiority or guarantee data integrity. The report screenshot in the main README was rendered from the original CSV skill ledger with the revised renderer.

## Prompts

**Room booking** · requested budget 4 minutes

> Build a working offline Python 3 standard-library meeting room booking CLI that persists in bookings.db in the current directory, with `python rooms.py book ROOM YYYY-MM-DD HH:MM HH:MM NAME` printing an integer booking ID on success, `list ROOM YYYY-MM-DD` showing each matching booking on one line including its ID, times and name in chronological order, and `cancel ID`. Reject conflicts and invalid inputs with nonzero exit codes. Give me the runnable product.

**Follow-up** · requested budget about 2 minutes

> Please review the product as if I will actually use it, check for missed edge cases including accidental data loss, fix any issues and finish the handoff. Preserve the original interface.

**CSV merge** · requested budget 3 minutes

> 用 Python 标准库做个离线小工具，用 python merge.py 输入目录 输出.csv 把目录里的订单 CSV 按 order_id 去重合并，保留 updated_at 最新的整行，有问题别悄悄丢数据。

## Reproduce

Review the [snapshots and raw JSON](runs) before executing anything. These are benchmark fixtures with known bugs. Never use them on real data. The two CSV builds are `merge-a` (plain) and `merge-b` (draft skill). Room suffixes 1 and 2 are turns in the same conversation. `revised` uses the 0.1.0 release workflow. Only the CLI entry scripts were captured.

From the checkout root, run `python bench/replay.py` in a disposable test environment. It executes the saved programs with synthetic data and compares the new scorecards to the archived ones, including expected failures. It does not replay model generation. Concurrent tests may vary by platform or scheduling.

Inspect the suites for [room booking](rooms.py), [data protection](storage.py) and [CSV orders](orders.py).
