"""Independent browser replay, with isolated copies and generated local accounts."""
import json, os, secrets, socket, subprocess, sys, tempfile, time, urllib.request, shutil, hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

base = Path.cwd()
case = sys.argv[1]
a, b, c = (case == key for key in ('native-a', 'native-b', 'forge-a'))
d = case == 'forge-b'
if not (a or b or c or d):
    raise ValueError(case)
work = tempfile.TemporaryDirectory(dir=base)
cwd = Path(work.name)
manifest = json.loads((base/(case+'-manifest.json')).read_text(encoding='utf8'))
for rel, sha in manifest.items():
    src = (base / case / rel).resolve()
    dst = (cwd / rel).resolve()
    if not src.is_relative_to(base / case) or not dst.is_relative_to(cwd):
        raise ValueError(rel)
    if hashlib.sha256(src.read_bytes()).hexdigest() != sha:
        raise ValueError('Source changed. Check the archive.')
    dst.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(src,dst)
url = ''
port = 0
process = None
password = secrets.token_hex(12)+'X9!'
def launch():
    global url, port, process
    if not port:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port = sock.getsockname()[1]
        url = f'http://127.0.0.1:{port}/'
    args = [sys.executable,'app.py']
    if d:
        args = [sys.executable,'crm.py','--port',str(port)]
    if c:
        if not (cwd/'harbor.db').exists():
            subprocess.run(args+['init'],cwd=cwd,check=True)
        args += ['serve','--port',str(port)]
    process = subprocess.Popen(args,cwd=cwd,env={**os.environ,'CRM_PORT':str(port)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(50):
        time.sleep(.15)
        try:
            urllib.request.urlopen(url,timeout=1).close()
            return
        except OSError:
            pass
    raise RuntimeError('startup failed')

def stop():
    if process:
        process.terminate()
        process.wait(6)

def click(selector):
    p.locator(selector).first.click(timeout=3000)
    p.wait_for_timeout(250)

def form(**fields):
    for k,v in fields.items():
        p.locator('form:visible [name='+k+']').fill(v)
    click('form:visible button.primary' if a or d else 'form:visible button[type=submit]')

def register(slug):
    p.goto(url)
    if d:
        click('[data-id=signup]')
        form(company='Northwind',name='Alex',email=slug+'@example.test',password=password)
        p.locator('aside nav').wait_for(state='attached')
        return
    click('[data-a="auth:register"]' if a else '[data-id=register]')
    kw = dict(slug=slug,password=password)
    if c:
        kw.update(name='Northwind',username='alex')
    else:
        kw.update(email='alex@example.test',name='Alex')
        kw['workspace' if a else 'team']='Northwind'
    form(**kw)
    p.locator('nav').wait_for(state='attached')

def customers():
    if b and p.locator('dialog[open]').count():
        click('[data-act=close]')
    if a and p.locator('[data-a=menu]').is_visible():
        click('[data-a=menu]')
    click('nav [data-a="page:companies"]' if a else 'nav [data-id=customers]' if b else 'nav [data-id=accounts]' if c else 'aside nav [data-id=客户]')
    p.locator('[type=search]').wait_for()

def add(name):
    customers()
    click('[data-a^="new:companies"]' if a else '[data-act=customer]' if b else '[data-act=new]' if c else '[data-act=accounts]')
    kw = dict(name=name)
    if b or c:
        kw['contact']='Sam'
    if c:
        kw['phone']='sam@example.test'
    form(**kw)
    expect(p.locator('body')).to_contain_text(name)

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=True)
    p=browser.new_page(viewport={'width':1280,'height':800})
    p.set_default_timeout(3600)
    try:
        launch()
        alpha='alpha-'+secrets.token_hex(3)
        register(alpha)
        add('Juniper Seed')
        if a:
            customers()
            click('[data-a^="edit:companies"]')
        elif b:
            click('dialog [data-act=customer]')
        else:
            click('[data-act=edit]')
        form(name='Juniper')
        customers()
        assert 'Juniper Seed' not in p.locator('body').inner_text()
        expect(p.locator('body')).to_contain_text('Juniper')
        print('Customer edit OK')
        add('Fairwind')
        stop()
        launch()
        p=browser.new_page()
        p.set_default_timeout(4500)
        p.goto(url)
        if d:
            form(email=alpha+'@example.test',password=password)
        else:
            form(**dict(slug=alpha,password=password,**(dict(username='alex') if c else dict(email='alex@example.test'))))
        p.locator('nav').wait_for(state='attached')
        print("Fresh sign-in OK")
        customers()
        for width in [1280,390]:
            p.set_viewport_size({'width':width,'height':820})
            p.wait_for_timeout(380)
            customers()
            assert all(s in p.locator('body').inner_text() for s in ['Juniper','Fairwind'])
            print('Restart + navigation',width,p.evaluate('document.documentElement.scrollWidth'))
            p.screenshot(path=str(base/f'{case}-{width}.png'))
        q=p.locator('[type=search]')
        q.fill('Juniper')
        p.wait_for_timeout(500)
        expect(p.locator('body')).to_contain_text('Juniper')
        expect(p.locator('body')).not_to_contain_text('Fairwind')
        print('Filtered to one')
        q.fill('missing')
        p.wait_for_timeout(500)
        print('Empty',p.locator('body').inner_text()[-95:].replace(chr(10),' '))
        p=browser.new_page()
        p.set_default_timeout(3800)
        register('beta-'+secrets.token_hex(3))
        add('Thistle')
        customers()
        expect(p.locator('body')).to_contain_text('Thistle')
        expect(p.locator('body')).not_to_contain_text('Juniper')
        print('Separated')
        click('[data-a^="new:companies"]' if a else '[data-act=customer]' if b else '[data-act=new]' if c else '[data-act=accounts]')
        form()
        print('Validation',p.locator('form:visible [name=name]').evaluate('e=>e.validationMessage'))
    except Exception as e:
        print('Failure',str(e)[:300],p.locator('body').inner_text()[-175:])
        raise
    finally:
        stop()
        browser.close()
