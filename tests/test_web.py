"""Run with ONEFORGE_BROWSER_TEST=1 and a local Python Playwright installation."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"plugins/oneforge/skills/oneforge/scripts"))
from oneforge_web import browser, viewport, local


class Pages(BaseHTTPRequestHandler):
    def do_GET(self):
        content = {
            "/bad": "<body><div style='width:700px'>wide</div></body>",
            "/error": "<body>broken<script>throw Error('test')</script></body>",
            "/": "<body><button>Continue</button></body>",
        }
        html = content.get(self.path, "missing")
        self.send_response(200 if self.path in content else 404)
        self.send_header("Content-Type","text/html")
        self.end_headers()
        self.wfile.write(html.encode())

    def log_message(self, *args):
        pass


class WebCheck(unittest.TestCase):
    def test_loopback_only(self):
        for url in ("file:///index.html", "https://localhost.example/", "https://user@localhost/", "https://example.org"):
            self.assertFalse(local(url))
        self.assertTrue(local("http://[::1]:5000"))

    @unittest.skipUnless(os.environ.get("ONEFORGE_BROWSER_TEST"),"opt in to browser tests")
    def test_browser_evidence(self):
        with ThreadingHTTPServer(("127.0.0.1",0), Pages) as http:
            url = f"http://127.0.0.1:{http.server_port}"
            threading.Thread(target=http.serve_forever,daemon=True).start()
            try:
                with browser() as engine:
                    with viewport(engine,url,390) as page:
                        page.get_by_role("button").click()
                    with viewport(engine,url+"/bad",1280):
                        pass
                    for path, reason in [("/bad","overflow"),("/error","Uncaught"),("/missing","did not load")]:
                        with self.assertRaisesRegex(AssertionError,reason):
                            with viewport(engine,url+path,390):
                                pass
            finally:
                http.shutdown()
