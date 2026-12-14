# Timing a local program

In a Python check launched via OneForge, the bundled helper can measure finite input and output, including startup and exit. Standard subprocess timeouts may exclude blocking stdin writes on some platforms. The helper uses an independent watchdog. It is a test budget, not hard real-time scheduling.

```python
import os, sys
sys.path.insert(0, os.environ["ONEFORGE_TOOLS"])
from oneforge_budget import measure
p, elapsed = measure([sys.executable, "app.py"], data, seconds=12)
p.check_returncode()
assert p.stdout == expected_bytes
print(f"{elapsed:.3f}s")
```

Prepare bounded bytes input, expected output and temporary storage first. Run one build at a time on the same machine. Include both a change that must affect the output and one that should have no effect. Check results on every iteration. Stop and report a timeout as exceeding the budget. Never use a timeout as an exact runtime. Choose another harness for persistent services or programs that spawn descendants. Only the direct child is stopped and all output is buffered in memory.
