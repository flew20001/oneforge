"""Run commands through the real UTF-8 service, including pipe flushing."""
import json
import subprocess
import sys


class Client:
    def __enter__(self):
        self.proc = subprocess.Popen([sys.executable, "app.py"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.count = 0
        return self

    def __exit__(self, kind, exc, tb):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=4)
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
        extra = self.proc.stdout.read()
        self.proc.stdout.close()
        if kind is None:
            assert self.proc.returncode == 0 and not extra, extra
            print(self.count, "responses verified")

    def line(self, line, expected):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        value = json.loads(self.proc.stdout.readline())
        if value != expected or (type(value) is bool) != (type(expected) is bool):
            raise AssertionError((line[:200], expected, value))
        self.count += 1

    def __call__(self, *args, expect=True):
        self.line(json.dumps(args, ensure_ascii=False), expect)
