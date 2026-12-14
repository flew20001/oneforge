# ◩ OneForge

**Describe the software once. Get a runnable project and a report showing what actually passed.**

[Website and demo](https://oneforge.pointycamel8.chatgpt.site) · [CRM trial](bench/crm/README.md) · [Download v0.4.1](https://github.com/flew20001/oneforge/releases/tag/v0.4.1) · [中文说明](docs/zh.md) · [RelayOps](bench/relay/README.md) · [GridShift](bench/grid/README.md) · [Web trial](bench/web/README.md) · [CLI trial](bench/README.md)

OneForge is a Codex plugin and a portable skill for coding agents. It turns a brief into acceptance checks, helps the agent test a working product, and saves enough context to pick up the job in a fresh chat. A local Python helper lists the files that changed and the checks that need to run again.

**Already have a web app?** [See a one-page QA report](https://github.com/flew20001/oneforge-check/blob/main/examples/lesson-progress.pdf) from a fictional learning app, or [request a $10 OneForge Check pilot](https://oneforge-check.pointycamel8.chatgpt.site/#pilot). We check one workflow of up to five steps in Chromium at desktop and phone widths, with screenshots and steps to reproduce any findings.

## Eight paired small tasks

Both groups passed 88/88 hidden inputs. The tests caught 39/40 simple faults without OneForge and 40/40 with it. In a follow-up with realistic rule changes, they caught 31/32 without and 29/32 with it. No consistent advantage emerged. [Read the limitations and replay all 16 GPT-6.2 Sol submissions](bench/short/README.md).

Version 0.4.1 adds directory metadata and icons. The skill is unchanged from 0.4.0. Use the Codex or portable installation below. The directory ZIP is a review package. [Privacy](https://oneforge.pointycamel8.chatgpt.site/privacy.html) · [Support](https://oneforge.pointycamel8.chatgpt.site/support.html)

## Preview an acceptance plan

> Use OneForge to build a multi-tenant CRM for a small sales team.

The agent gets suggested journeys for CRM, inventory, booking and help desk software. It checks them against your request, records assumptions and can replace or add goals. Shared workspaces add membership and isolation cases. Commercial briefs also call out external deployment work, separately from local passes. A template can misinterpret ambiguous, negative or mixed requests. Review its scope.

**CRM trial.** Both groups scored 100/100 on local functionality and delivery. No build was ready to go live. In a separate exploratory check the generated tests caught 8/12 injected faults without OneForge and 11/12 with it. Two runs per group are insufficient to predict future results. [Read every result and replay the trial](bench/crm/README.md). [Watch the local build](https://oneforge.pointycamel8.chatgpt.site/#trial) or [inspect a synthetic delivery report](https://oneforge.pointycamel8.chatgpt.site/report.html).

Try the planner in an empty directory with FORGE set as described below. The first command only prints JSON. The second initializes a new plan, refusing existing plans. It stores goals and assumptions instead of the original prompt.

```text
python FORGE brief "Build an inventory tool"
python FORGE brief "Build an inventory tool" --check "returns=Process a returned item once" --apply
```

Use `--profile general`, `--tenancy single`, or `--omit ID` to override defaults. A later `report` is only as good as the tests behind it. [Tell us what worked or what you would pay for](https://github.com/flew20001/oneforge/issues/new?template=field-test.yml). Use fictional data. All responses are public.

## Another example

> Use OneForge to build an offline tool that merges order CSVs, keeps the most recent row per order and protects the last good export if a file is broken.

![OneForge local report from the order merge trial](docs/report.png)

The screenshot shows two groups of agent-authored checks. A separate black-box suite evaluated the resulting software. [Both versions passed all 19 CSV checks](bench/README.md).

## Test interacting workflows

When several actions update the same data, follow the state across the whole sequence. What happens when a batch is rejected at the last step, two clients submit competing writes or an old request is retried after restart?

- `unchanged` checks both rejection and the state before and after the operation.
- `race` starts independent client calls together. Check their combined result and the final state.
- `explore` compares the product with a reference model after each step and identifies the failing seed and step number.
- `measure` puts a wall-clock budget around a direct child process, including blocked standard input. [Timing guide](plugins/oneforge/skills/oneforge/references/timing.md)

**What improved?** The initial builds tied on all 100 order-service checks and all 60 spreadsheet checks. In an extra experiment the native app's own tests caught 9 of 12 injected response defects, 0.2 caught 11 and the 0.3 candidate caught 12. The native workbook handled unrelated edits faster in a separate aggregate test. With the bottleneck specified, both sessions repaired the same native app. The plugin-assisted repair used 20.7% less median time on one specific workload. [See the original performance results and paired repair](bench/grid/README.md).

See [the workflow and helper examples](plugins/oneforge/skills/oneforge/references/stateful.md). The [100-point RelayOps pilot](bench/relay/README.md) includes all three submissions, a repeat run and a separate volume diagnostic. [Download the interactive scorecard](https://github.com/flew20001/oneforge/releases/download/v0.3.0/oneforge-trial-0.3.0.html) and open the file locally.

## Continue work across sessions

- **Resume in another conversation.** Save the last milestone, decisions and next step. Compare file paths and contents at handoff, even in a folder without Git.
- **Rerun reviewed checks.** Review a set of local scripts once per snapshot. A change in the source tree stops the suite. Concurrent writers cannot overwrite a running check.
- **Test real browser flows.** The optional [Playwright helper](plugins/oneforge/skills/oneforge/references/browser.md) checks local pages at multiple widths, catches uncaught page errors and flags horizontal overflow.

[See the web app comparison and its limitations](bench/web/README.md). The plain agent and both skill versions passed the same 36 checks.

## Install in Codex

Use a recent Codex CLI with support for `codex plugin add`. The local tool needs Python 3.10+ and file and terminal access. The core requires no third-party packages or separate OneForge account. Browser checks additionally need Playwright and a compatible browser. The host model still uses its own allowance.

```sh
codex plugin marketplace add flew20001/oneforge --ref v0.4.1
codex plugin add oneforge@oneforge-lab
```

Start a fresh session in an empty project and mention OneForge in the request. If your CLI cannot load Git marketplaces, [download the Codex zip](https://github.com/flew20001/oneforge/releases/download/v0.4.1/oneforge-codex-0.4.1.zip), extract it, run `codex plugin marketplace add .` from the extracted root, then run the second command above.

## Install in DeepSeek Harness

Extract the [skill zip](https://github.com/flew20001/oneforge/releases/download/v0.4.1/oneforge-skill-0.4.1.zip) into your project's `.dsh/skills/` folder so the file is at `.dsh/skills/oneforge/SKILL.md`. Open that project and ask the agent to use OneForge. Requires the [filesystem skill provider](https://github.com/deepseek-ai/deepseek-harness/tree/bb6cdc38265d7e445b9ae6e18ff025cc918a9b87/packages/skill/skill-filesystem). Provider discovery and loading were tested locally. Model execution was tested in Codex only.

## What you get

- A product built by your existing coding agent, plus launch instructions and written assumptions.
- A local `.oneforge/plan.json` with acceptance goals, outcome, source hash, time and exit code. The agent can read this after interruptions.
- A self-contained `.oneforge/report.html`. Open it in a browser. Regenerate after edits to expose stale results.

## Try the evidence tool directly

From the repository root, set `FORGE` to the absolute path to `plugins/oneforge/skills/oneforge/scripts/forge.py`. In a disposable product directory, run these examples with that path in place of `FORGE`.

```text
python FORGE init --check "boot=CLI prints its help"
python FORGE run boot -- python app.py --help
python FORGE status
python FORGE report
```

The command after `--` must be a trusted local check that exits nonzero on failure. Use `run --timeout 60 boot -- ...` to change the 120-second timeout. Use `add --check "id=goal"` to extend the plan. Run one check at a time. Status and report exit with 1 when incomplete, and 0 when all named checks have current passes.

## Continue in a fresh conversation

In the same product folder, ask your agent to use OneForge, read the last checkpoint and implement the next change. You can inspect the transition yourself.

```text
python FORGE checkpoint --summary "Order merge is working" --decision "Keep IDs as text" --next "Check a second import"
python FORGE resume
python FORGE resume --json
```

The checkpoint stores a relative path and digest for each tracked file locally. Resume is read-only and lists changed paths, assumptions and unfinished checks. The latest checkpoint replaces the previous summary and next step. Decision notes accumulate. It never replays chat history.

For repeatable checks, put a Python test entry point at `checks/<id>.py` for each planned goal. Review scripts and their dependencies. Use the full snapshot printed by `resume` for the code you just reviewed.

```text
python FORGE verify --reviewed DIGEST
python FORGE verify --reviewed DIGEST boot
python FORGE status
python FORGE report
```

Omit IDs for a full suite. Supply IDs to run a subset. A missing script stops the batch before the first check. Each script runs in a new Python process at the product root. Existing CI or non-Python checks can still use `run`. The digest only identifies the reviewed files. It cannot assess code safety or the quality of the tests. Version 0.1 plans remain readable.

## Boundaries

- The plugin depends on the host agent following the workflow. It cannot certify production readiness, grant permissions, or provide a deployment service.
- Each check runs locally with the caller's permissions. Inspect commands, use disposable data and keep secrets out of labels. The timeout covers the direct process. A check that starts services should clean them up.
- The helper reads file names and contents under the working directory. See [exclusions](plugins/oneforge/skills/oneforge/scripts/session.py) for caches, dependency directories and the ledger. Use a small source root without links and keep generated data outside it. The digest excludes external state, permissions and dependency versions outside the snapshot. A changed file invalidates a previous pass on the next check of status. The report itself is static.
- Keep `.oneforge/` private and out of version control. The ledger is editable and contains no signed attestations. The helper makes no network requests. Your chosen AI provider and commands follow their own data policies.

## Verify the release

Run `python -m unittest discover -s tests` for the tool tests. Set `ONEFORGE_BROWSER_TEST=1` to include live browser checks. Run `python pack.py` to build both archives. [Experiment instructions](bench/README.md) include a replay command. Share a minimal synthetic example in [Issues](https://github.com/flew20001/oneforge/issues) if something fails. Omit private data.
