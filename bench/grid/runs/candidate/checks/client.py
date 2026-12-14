"""Black-box checks use one fresh process per context, never import the engine."""
import json
import subprocess
import sys
from threading import Timer


class Client:
    def __enter__(self):
        self.child = subprocess.Popen(
            [sys.executable, "app.py"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            encoding="utf-8")
        self.count = 0
        self.timer = Timer(30, self.child.kill)
        self.timer.start()
        return self

    def __exit__(self, kind, exc, trace):
        try:
            self.child.stdin.close()
            extra = self.child.stdout.read()
            self.child.stdout.close()
            status = self.child.wait(timeout=5)
            if kind is None:
                if extra or status:
                    raise AssertionError((extra, status))
                print(f"{self.count} responses checked")
        finally:
            self.timer.cancel()
            if self.child.poll() is None:
                self.child.kill()
                self.child.wait()

    def line(self, expected, text):
        self.child.stdin.write(text + "\n")
        self.child.stdin.flush()
        result = self.child.stdout.readline()
        if not result.endswith("\n"):
            raise AssertionError(f"no response for {text[:120]}")
        actual = json.loads(result)
        self.count += 1
        if actual != expected or isinstance(actual, bool) != isinstance(expected, bool):
            raise AssertionError(f"{text[:180]} expected {expected!r}, got {actual!r}")

    def __call__(self, expected, *command):
        self.line(expected, json.dumps(command, ensure_ascii=False))

    def get(self, sheet, **values):
        for loc, expected in values.items():
            self(expected, "get", sheet, loc)

    def raw(self, sheet, **values):
        for loc, expected in values.items():
            self(expected, "raw", sheet, loc)
