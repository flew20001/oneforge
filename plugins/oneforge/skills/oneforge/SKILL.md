---
name: oneforge
description: Build or extend a runnable software product from a short brief, including 一句话开发软件, with autonomous design choices and evidence from real acceptance checks. Use for end-to-end app, service or CLI delivery and resuming such builds. Skip isolated snippets, advice and small unrelated fixes.
---

# OneForge

Give the user a working first version in their language. Start from their brief, use the available coding tools, and finish the work in this turn when feasible. Keep the interaction short. The user should get a launch command or working preview and know exactly what was exercised.

## Translate the brief into observable outcomes

Inspect the project, its instructions and existing work. Use a new folder for a new product if the current project is unrelated. Keep the local project intact. Infer reversible defaults from the user and the repository. Record consequential assumptions briefly. Ask only about decisions that block safe progress. Authorization to build locally does not grant permission to publish, spend money or affect external data.

Define small, stable acceptance IDs for the user's goals. For the riskiest flow, specify a starting state, action and observable result, plus what must remain unchanged on rejection. Include a recovery or restart when persistence matters. See [journeys](references/journeys.md) when selecting edge cases. Keep unrequested features out.

## Work from the outside in

Build a thin working path from the actual entry point through storage to a visible result, then cover the remaining requirements. Respect the project's stack. For a UI, implement usable empty, busy, error and populated states where relevant, keyboard access and a responsive layout. Inspect the rendered result when a browser is available. Use synthetic data in a disposable environment.

For each critical path write a repeatable black-box check with expected values derived from the brief independently of the implementation. Exercise the shipped interface, including the documented startup steps. Test an intentionally bad input or known wrong outcome to catch a check that always passes. Keep the project's existing tests. Never relax a check to fit a bug.

## Record evidence

Use Python 3.10+ and `scripts/forge.py` beside this skill. Run from the product root. Replace FORGE with the absolute path to that script. Keep .oneforge/ local. Use non-sensitive labels. These examples illustrate the syntax, choose IDs and commands for this product.

```text
python FORGE status
python FORGE init --check "flow=Complete the main workflow" --check "guard=Reject invalid input without a write" --assume "Local use"
python FORGE run flow -- python tests/journey.py
python FORGE run guard -- python tests/rejection.py
python FORGE status
```

On a new project status reports no plan. On resume read the existing plan and inspect current files before changing them. Use `add --check "id=goal"` for new goals. Review each command before running it. Only run trusted, non-interactive local tests with meaningful exit codes. The tool stores outcomes, never replays commands. Run test servers inside a check with teardown. Keep test data outside the source tree. Run checks sequentially after the last edit, including docs. A changed snapshot invalidates prior results. A failed or stale check is unfinished. Fix the cause and retest. Stop blind retries after two identical failures and diagnose the blocker. If the tool is unavailable, run native checks and name the missing coverage.

## Fresh review before handoff

Take one review pass as a new user without asking for another turn. Trace the first launch and the most destructive action. For tools that modify local data, test a synthetic unrelated file or database at the expected path, including a misleadingly similar schema. Check its contents remain unchanged on refusal. Prefer explicit ownership or format checks, atomic updates and a recovery path. Test read-only operations for unintended writes. Record the relevant check before claiming success. Do not use live data.

Run `python FORGE report` after the last check and give the user the local `.oneforge/report.html` link when available. This is a snapshot, regenerate after edits.

## Handoff

Give exact setup and launch instructions, evidence with counts, key assumptions, and remaining limitations. Include a short runbook in the project when useful. Distinguish tested local behavior, manual observations and unverified deployment. A green report covers only its named checks. Never call it production certification.
