# Delivering a product with interacting workflows

Use these techniques where multiple actions share durable state. Scale the work to the brief. A small utility rarely needs this machinery.

## Design the hard boundaries first

Write a compact contract table in your own working notes or test data. Give each requirement a responsible module, entry point, observable success result and failure invariant. Cross-check this against the brief at the end. Choose the smallest representation that can reconstruct every required historical result.

- Draw the transitions, including implicit changes caused by time, retries or deletion. For each transition name the allowed source states, who may invoke it, what changes together and what must never change. List the reverse operation, if any. Record original provenance separately from current counters.
- Treat rejection and replay as distinct paths. Decide when identity, permissions, syntax, type validation, a cached request, mutable business rules and side effects are evaluated. Recheck ordering against the contract. Keep a successful result immutable if the caller needs an exact replay. Compare JSON types deliberately where a language equates booleans and numbers. Validate nested collections before making writes.
- Establish the transaction boundary before wiring handlers. A read followed by a write must still be correct with a second process. Coordinate through the durable store. Keep aggregate views, logs and retry records consistent with committed state. On rejection check the entire affected set, including earlier elements of a batch. Check startup on an existing file and restart with pending work.
- Derive arithmetic from the specification with integers or exact rational numbers. Compute partial deltas by subtracting cumulative endpoints. Preserve deterministic sort and tie rules. Check tiny residuals, complete reversals and values beyond exact binary floating-point precision.
- Consider a competing actor, stale state and a second namespace on every critical path. Compare the public read models after the same change. Avoid reproducing one bug in several independent calculations.

## Plan for the session budget

Get a runnable vertical slice early. For a detailed API brief, inventory routes and error cases first. Implement the whole contract before polishing secondary features. Reserve time to launch two clean processes, verify the interactions and fix discrepancies. If interrupted, record the next failing reproduction, without secrets.

## Probe interactions

Write at least one meaningful multi-step test of the highest-risk invariant. Use independent expected values and real entry points. First exercise a short hand-computed example. Then vary the order, split a quantity, replay an earlier action after later changes, change scope or stop and restart. Compare all observable consequences. Include a rejection after partial progress, a race if concurrent use is required, and an exact boundary.

The optional helper below is included with OneForge. It requires no server framework. In a local Python check launched with `forge.py verify` or `run`, import it via the injected path.

```python
import os, sys
sys.path.insert(0, os.environ["ONEFORGE_TOOLS"])
from oneforge_trials import race, unchanged, explore

# Supply project-specific functions. Each snapshot must return JSON-compatible data.
unchanged(read_public_state, submit_invalid_batch, rejected=lambda r: r.status == 409)
results = race([client_a.reserve, client_b.reserve])
assert sorted(r.status for r in results) == [201, 409]
assert remaining() == 0
```

Use bounded local clients with timeouts and independent connections. The barrier aligns call starts. Always assert the resulting state. Race order is unspecified.

`explore(make_fixture, step, observe, seeds=range(6), steps=20)` creates a disposable context per seed. The context manager yields the fixture. `step(fixture, rng, index)` sends one operation and updates a separate reference model. `observe(fixture)` returns (expected, actual) JSON-compatible views. Both are compared initially and after each step. Keep the reference model simpler than the implementation. A failing step reports the seed and shortest observed failing prefix. Rerun with that seed and step count. Preserve the reproducer as a regression check. Do not put sensitive data into the model or diagnostics.
