# Browser journeys

Use an existing browser test setup when available. Otherwise, if Python Playwright and a Chromium browser are installed, a `checks/ui.py` file run by `verify` can import the bundled helper. This pattern assumes a test server that binds a loopback port and a fresh database in a temporary directory. Provide startup, readiness and teardown for the actual project. Stop the server in a finally block. Do not depend on services already running on a developer's machine.

```python
import os
import sys
sys.path.insert(0, os.environ["ONEFORGE_TOOLS"])
from oneforge_web import browser, viewport, layout
from playwright.sync_api import expect

def check_ui(url):
    with browser() as engine:
        for width in (390, 1280):
            with viewport(engine, url, width) as page:
                name = f"Sample {width}"
                field = page.get_by_role("textbox", name="Item")
                field.fill(name)
                page.get_by_role("button", name="Save").click()
                expect(page.get_by_text(name, exact=True)).to_be_visible()
                layout(page)
                page.reload()
                expect(page.get_by_text(name, exact=True)).to_be_visible()
```

Use actual controls and user-visible expectations. Test a second action and a rejected input when appropriate. Wait for the saved state before reloading. Inspect screenshots locally for clipped controls and readability. A layout check only measures body height and document overflow. It cannot establish visual quality or accessibility. The helper flags uncaught page exceptions. It blocks non-loopback HTTP requests and service workers in its browser context, but does not sandbox scripts or the server. Use trusted local fixtures only. If browser execution is unavailable, record that limitation and run the remaining checks.
