"""Wrap the CLI in an isolated copy to measure its own black-box tests."""
import json
from pathlib import Path
import runpy
import sys
from io import BytesIO, TextIOWrapper
from oracle import eligible

root = Path(__file__).parent
task, mode = (root/'mode.txt').read_text().split()
raw = sys.stdin.buffer.read()
sys.stdin = TextIOWrapper(BytesIO(raw),encoding='utf8')
output = BytesIO()
console = sys.stdout
sys.stdout = TextIOWrapper(output,encoding='utf8',write_through=True)
try:
    runpy.run_path(str(root/'original_cli.py'),run_name='__main__')
except SystemExit as stop:
    if stop.code:
        raise
sys.stdout.flush()
data = output.getvalue()
sys.stdout = console
if mode != 'base':
    try:
        x,y = json.loads(raw),json.loads(data)
        if mode.startswith('rule'):
            from rules import changed
            wrong = changed(task,x,y,int(mode[-1]))
            hit = wrong != y
        else:
            hit = mode in eligible(task,x,y)
    except (TypeError, ValueError, IndexError, KeyError, ZeroDivisionError):
        hit = False
    if hit:
        (root/'activated').touch()
        if mode.startswith('rule'):
            pass
        elif y is None:
            wrong = [] if task in ('split','merge','rank','expiry') else 0
        elif isinstance(y,list):
            wrong = y[:-1] if y else [0]
        else:
            wrong = y+1
        data = json.dumps(wrong).encode('utf8') + b'\n'
console.buffer.write(data)
