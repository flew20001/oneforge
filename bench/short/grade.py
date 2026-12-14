"""Grade reviewed submissions in disposable copies. Use only on trusted sources."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from oracle import CASES

HERE = Path(__file__).resolve().parent
FLAGS = ['normal','invalid','zero','edge','large']


def execute(folder, script, data=b'', limit=5):
    try:
        r = subprocess.run([sys.executable,script],cwd=folder,input=data,timeout=limit,
                           capture_output=True,env={**os.environ,'PYTHONUTF8':'1'})
        return r.returncode, r.stdout
    except subprocess.TimeoutExpired:
        return None,b''


def same(a,b):
    return type(a) is type(b) and (a==b if type(a) is not list else
        len(a)==len(b) and all(same(x,y) for x,y in zip(a,b)))


def grade(src, rules=False):
    task = src.name.split('-')[0]
    misses, caught, activated, errors = [], [], [], []
    with TemporaryDirectory() as td:
        copy = Path(td)/'app'
        shutil.copytree(src,copy,ignore=shutil.ignore_patterns('.oneforge','__pycache__','.git'))
        for i,(x,y) in enumerate(CASES[task],1):
            code,data = execute(copy,'app.py',json.dumps(x,ensure_ascii=False).encode('utf8'))
            try:
                ok = code==0 and same(json.loads(data),y)
            except ValueError:
                ok = False
            if not ok:
                misses.append(i)
        raw = execute(copy,'check.py',limit=45)[0] if (copy/'check.py').is_file() else 'missing'
        baseline = 'raw failure'
        if raw==0 and (copy/'app.py').is_file():
            (copy/'app.py').rename(copy/'original_cli.py')
            for name in ('oracle.py','proxy.py','rules.py'):
                shutil.copyfile(HERE/name,copy/('app.py' if name=='proxy.py' else name))
            for flag in ['base']+(['rule'+str(i) for i in range(4)] if rules else FLAGS):
                test = Path(td)/flag
                shutil.copytree(copy,test,ignore=shutil.ignore_patterns('__pycache__'))
                (test/'mode.txt').write_text(task+' '+flag)
                code = execute(test,'check.py',limit=45)[0]
                if flag=='base':
                    baseline = code
                    if code!=0:
                        break
                elif (test/'activated').exists():
                    activated.append(flag)
                    if code is None:
                        errors.append(flag)
                    elif code!=0:
                        caught.append(flag)
                elif code!=0:
                    errors.append(flag)
    return dict(missed=misses,raw=raw,baseline=baseline,activated=activated,caught=caught,errors=errors)


if __name__=='__main__':
    rules = '--rules' in sys.argv
    for path in (p for p in sys.argv[1:] if p!='--rules'):
        src=Path(path).resolve()
        row=grade(src,rules)
        print(json.dumps({src.name:row}),flush=True)
