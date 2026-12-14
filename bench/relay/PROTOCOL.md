# RelayOps scoring protocol

Freeze this file, BRIEF.md and check.py before generation. Each isolated session receives the same specification and brief to implement it, with access to its assigned skill only. No network except loopback. Same default Codex model, independent fresh sessions. Target budget ten minutes per build, not strictly metered tokens or equal inference. Score the completed first submission only. No feedback from the external oracle during generation. Do not tune the skill between builds.

Run the three groups once each. Plain receives no skill. Previous uses 0.2.0. Candidate uses the 0.3 workflow. Evaluate programs in separate disposable directories with synthetic inputs. Publish all three outcomes including regressions. Report score differences as percentage points. If the native score is already perfect, claim no measurable improvement.

The ten groups in check.py have ten binary points each, total 100. The last group uses ten seeded multi-step traces. The first nine include related probes so points are not statistically independent. A blocked probe scores zero. Full completion requires 100. Report partial scores, never label an entire implementation worthless for missing one check. Record any harness corrections explicitly, applying them to every group. Rerun all submitted applications to detect flaky behavior. The first valid run is the headline, with repeat results alongside it.

This is a purpose-built fulfillment service, not a third-party benchmark. The author of the workflow also designed the test. The experiment is a case study, not a population estimate. It measures functional contracts, not security, sustained production load or UI quality.
