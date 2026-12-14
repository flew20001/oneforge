"""Run only on reviewed local submissions in an isolated trial directory."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

NAMES = ("baseline", "cent", "contact", "date", "complete", "stage", "customer")


def profile(case):
    if case == 'native-a':
        return 'schema.sql', 'companies', 'contacts', 'name', 'tasks', [
            ['-m', 'pytest', 'tests', '-q', '-x'], ['browser_test.py']]
    if case == 'native-b':
        return 'schema.sql', 'customers', 'customers', 'contact', 'events', [
            ['-m', 'unittest', 'discover', '-s', 'tests', '-f'], ['-m', 'tests.browser']]
    if case == 'forge-a':
        return 'storage.py', 'accounts', 'accounts', 'contact', 'tasks', [
            ['checks/' + key + '.py'] for key in
            'accounts pipeline followup scope rejection membership recovery restore race ownership identity ui'.split()]
    if case == 'forge-b':
        return 'storage.py', 'accounts', 'contacts', 'name', 'tasks', [
            ['checks/' + key + '.py'] for key in
            'accounts pipeline followup scope rejection membership recovery restore race ownership ui'.split()]
    raise ValueError(case)


def mutation(case, name):
    _, customers, contacts, field, tasks, _ = profile(case)
    table, event, update = {
        'cent': ('deals', 'INSERT', 'cents=NEW.cents+1'),
        'contact': (contacts, 'INSERT', f"{field}='Replaced'"),
        'date': (tasks, 'INSERT', "due=date(NEW.due,'+1 day')"),
        'complete': (tasks, 'UPDATE OF done', 'done=0'),
        'stage': ('deals', 'UPDATE OF stage', 'stage=OLD.stage'),
        'customer': (customers, 'INSERT', "name=NEW.name||'X'")
    }[name]
    condition = " WHEN NEW.due IS NOT NULL AND NEW.due<>''" if name == 'date' else ''
    return (f"CREATE TRIGGER IF NOT EXISTS trial_{name} AFTER {event} ON {table}{condition} "
            f"BEGIN UPDATE {table} SET {update} WHERE id=NEW.id; END;")


def trial(case, name, base, hashes):
    schema, *_, commands = profile(case)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        root = Path(tmp)
        for rel, sha in hashes.items():
            origin = (base / case / rel).resolve()
            dst = (root / rel).resolve()
            if not origin.is_relative_to(base / case) or not dst.is_relative_to(root):
                raise ValueError('Bad path')
            if hashlib.sha256(origin.read_bytes()).hexdigest() != sha:
                raise ValueError(f"Input changed: {rel}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origin, dst)
        if case == 'forge-b':
            (root / '.oneforge').mkdir(exist_ok=True)
        if name != 'baseline':
            path = root / schema
            sql = mutation(case, name)
            if case == 'forge-b':
                code = path.read_text(encoding='utf8')
                marker = 'with closing(sqlite3.connect(":memory:")) as template:'
                assert code.count(marker) == 1
                path.write_text(code.replace(marker, f"SCHEMA += {sql!r}\n" + marker), encoding='utf8')
            else:
                with path.open('a', encoding='utf8') as file:
                    if schema.endswith('.py'):
                        file.write(f"\nSCHEMA += {sql!r}\n")
                    else:
                        file.write(f"\n{sql}\n")
        with (base / f'{case}-{name}.log').open('wb') as log:
            for args in commands:
                proc = subprocess.run([sys.executable, *args], cwd=root, stdout=log,
                                      stderr=subprocess.STDOUT, timeout=100,
                                      env={**os.environ, 'PYTHONUTF8':'1'})
                if proc.returncode:
                    return 'review ' + ' '.join(args)
        return 'green'


if __name__ == '__main__':
    base = Path.cwd()
    for case in sys.argv[1:]:
        profile(case)
        hashes = json.loads((base / (case + '-manifest.json')).read_text())
        for name in NAMES:
            result = trial(case, name, base, hashes)
            print(case, name, result, flush=True)
            if name == 'baseline' and result != 'green':
                break
