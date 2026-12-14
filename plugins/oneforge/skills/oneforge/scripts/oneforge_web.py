"""Optional Playwright helper for local, synthetic browser checks."""
from contextlib import contextmanager
from urllib.parse import urlsplit


def local(url):
    try:
        parts = urlsplit(url)
        return (parts.scheme in {"http", "https"} and
                parts.hostname in {"127.0.0.1", "localhost", "::1"} and
                parts.username is None and parts.password is None)
    except ValueError:
        return False


def layout(page):
    page.evaluate("document.fonts.ready")
    metrics = page.evaluate("""() => ({
        page: document.documentElement.scrollWidth, screen: window.innerWidth,
        visible: !!document.body && document.body.getBoundingClientRect().height > 0
    })""")
    if not metrics["visible"]:
        raise AssertionError("No laid-out document body")
    if metrics["page"] > metrics["screen"] + 1:
        raise AssertionError(f"Horizontal overflow: {metrics['page']}px on {metrics['screen']}px")


@contextmanager
def browser():
    from playwright.sync_api import sync_playwright, Error
    with sync_playwright() as api:
        for channel in (None, "chrome", "msedge"):
            try:
                instance = api.chromium.launch(channel=channel, headless=True)
                break
            except Error as exc:
                last = exc
        else:
            raise RuntimeError("No working Chromium browser. Check Playwright setup.") from last
        try:
            yield instance
        finally:
            instance.close()


@contextmanager
def viewport(instance, url, width, *, height=840, timeout=5000):
    """Exercise a fresh local page. Check the visible state with layout() after each action."""
    if not local(url):
        raise ValueError("Use a loopback HTTP URL with synthetic test data")
    ctx = instance.new_context(viewport={"width": width, "height": height},
                               service_workers="block", reduced_motion="reduce")
    try:
        ctx.route("**/*", lambda route: route.continue_() if local(route.request.url)
                  else route.abort())
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(timeout)
        response = page.goto(url, wait_until="domcontentloaded")
        if response is None or not response.ok or not local(page.url):
            raise AssertionError("The local page did not load successfully")
        yield page
        layout(page)
        if errors:
            raise AssertionError("Uncaught browser error: " + errors[0])
        print(f"Browser {width} x {height} | layout and page errors checked")
    finally:
        ctx.close()
