# ◩ OneForge

**Describe the software once. Get a runnable project and a report showing what actually passed.**

[Download v0.1.0](https://github.com/flew20001/oneforge/releases/tag/v0.1.0) · [中文说明](docs/zh.md) · [Comparison & raw results](bench/README.md)

OneForge is a small Codex plugin and a portable skill for coding agents. It asks your agent to choose practical defaults, build through the real entry point, test failure paths, and review the most destructive action before handing over the project. Its Python helper tracks checks against a local snapshot of the source.

> Use OneForge to build an offline tool that merges order CSVs, keeps the most recent row per order and protects the last good export if a file is broken.

![OneForge local report from the order merge trial](docs/report.png)

The screenshot shows two groups of agent-authored checks. A separate black-box suite evaluated the resulting software. [Both versions passed all 19 CSV checks](bench/README.md).

## Install in Codex

Use a recent Codex CLI with support for `codex plugin add`. The local tool needs Python 3.10+ and file and terminal access. No extra Python packages or separate OneForge account are required. The host model still uses its own allowance.

```sh
codex plugin marketplace add flew20001/oneforge --ref v0.1.0
codex plugin add oneforge@oneforge-lab
```

Start a fresh session in an empty project and mention OneForge in the request. If your CLI cannot load Git marketplaces, [download the Codex zip](https://github.com/flew20001/oneforge/releases/download/v0.1.0/oneforge-codex-0.1.0.zip), extract it, run `codex plugin marketplace add .` from the extracted root, then run the second command above.

## Install in DeepSeek Harness

Extract the [skill zip](https://github.com/flew20001/oneforge/releases/download/v0.1.0/oneforge-skill-0.1.0.zip) into your project's `.dsh/skills/` folder so the file is at `.dsh/skills/oneforge/SKILL.md`. Open that project and ask the agent to use OneForge. Requires the [filesystem skill provider](https://github.com/deepseek-ai/deepseek-harness/tree/bb6cdc38265d7e445b9ae6e18ff025cc918a9b87/packages/skill/skill-filesystem). Provider discovery and loading were tested locally. Model execution was tested in Codex only.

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

## Boundaries

- The plugin depends on the host agent following the workflow. It cannot certify production readiness, grant permissions, or provide a deployment service.
- Each check runs locally with the caller's permissions. Inspect commands, use disposable data and keep secrets out of labels. The timeout covers the direct process. A check that starts services should clean them up.
- The helper reads file names and contents under the working directory. See [exclusions](plugins/oneforge/skills/oneforge/scripts/forge.py) for caches, dependency directories and the ledger. Use a small source root without links and keep generated data outside it. The digest excludes external state, permissions and dependency versions outside the snapshot. A changed file invalidates a previous pass on the next check of status. The report itself is static.
- Keep `.oneforge/` private and out of version control. The ledger is editable and contains no signed attestations. The helper makes no network requests. Your chosen AI provider and commands follow their own data policies.

## Verify the release

Run `python -m unittest discover -s tests` for the tool tests and `python pack.py` to build both archives. [Experiment instructions](bench/README.md) include a replay command. Share a minimal synthetic example in [Issues](https://github.com/flew20001/oneforge/issues) if something fails. Omit private data.
