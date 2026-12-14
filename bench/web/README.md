# A web app, then a fresh conversation

Three isolated Codex sessions received the same Chinese request. Each was asked to work for up to five minutes using the same local Python, SQLite and browser tools. One had no skill, one loaded the tagged 0.1.0 skill and the third loaded the 0.2 release candidate. Each started in an empty directory.

> 用 Python 标准库和 SQLite 做个漂亮的本地维修工单网页，运行 python app.py --port 端口 --db 文件，网页能新增工单、搜索、标记完工、导出未完成工单 CSV，手机也能用；提供 JSON 接口 POST /api/jobs 接收 customer 和 issue，GET /api/jobs 返回含 id、customer、issue、done 的数组，POST /api/jobs/{id}/done 完工，GET /open.csv 导出。

| Condition | HTTP, CSV and storage | 390 px | 1280 px | Total |
| --- | ---: | ---: | ---: | ---: |
| [Plain](runs/plain.json) | 20/20 | 8/8 | 8/8 | 36/36 |
| [OneForge 0.1](runs/old.json) | 20/20 | 8/8 | 8/8 | 36/36 |
| [OneForge 0.2 candidate](runs/oneforge.json) | 20/20 | 8/8 | 8/8 | 36/36 |

**The functional results tied.** A single generation per condition tells us little about general build quality, cost or speed. The task specifies routes and fields. We did not score aesthetics, accessibility, security or production deployment. The two widths were simulated in Chrome on Windows, with Python 3.12.7.

## Can a new session pick up the work?

We copied the 0.2 project with its local checkpoint, added a synthetic handoff line to its README, and opened a separate session without the previous chat. Only the new session was given this follow-up.

> 上次的工单网站继续做，加一个撤销完工的按钮和 POST /api/jobs/{id}/reopen 接口。撤销的工单应该重新出现在待处理列表和 CSV 里。保留原有功能。

It identified and preserved the README edit. The resulting app passed the original 36 checks and [10 extra checks](runs/resumed.json). They covered repeating a request, an unknown ID, the exact records, persistence across restart, CSV contents, and the button and open queue at both widths. No corresponding no-skill handoff was tested. This is a continuity demonstration only.

![Repair queue after the follow-up, with two synthetic jobs](../../docs/repair.png)

## Repeat the application checks

The [fixtures](runs) contain only the generated app and HTML plus scorecards. They omit local plans, prompts beyond the briefs above, development tests and session files. This replays the external tests against saved apps. It does not regenerate the apps or replay the handoff.

Review the code first. Run in a disposable environment with Python 3.10+, Python Playwright and Google Chrome available. From the repository root use a fresh output path.

```sh
python bench/web/check.py bench/web/runs/plain --output plain.json
python bench/web/check.py bench/web/runs/old --output old.json
python bench/web/check.py bench/web/runs/oneforge --output oneforge.json
python bench/web/check.py bench/web/runs/resumed --handoff --output resumed.json
```

The harness starts the local app with a disposable database and a port chosen by the OS. The browser checks search, creation, reload, completion, downloading the actual file, uncaught exceptions and page width. Selectors were adapted to the generated controls after inspection. The fixtures share the same selectors. These checks should not be used as a generic web benchmark.

In an early run the Edge driver exited during download teardown. We discarded those attempts, used independent Chrome sessions and reran each group. The 0.2 candidate's own browser test allowed a driver warning. The follow-up removed that workaround and the release prefers installed Chrome over Edge when Playwright's bundled browser is unavailable. The final external checks independently ran without that workaround. The release also adds checkpoint details to the HTML report.
