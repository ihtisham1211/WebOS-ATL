#!/usr/bin/env python3
"""fakecbe.py: a stand-in for the TV web engine helper (atlcbe) on the harness, to test ATL's side of the control
protocol. It answers "load" with started/finished, then reports the app-scheme link the page would open the way the
engine does: FAKE_MODE=aborted ("aborted <url>"), failed ("failed -302 <url>") or both (failed, then aborted).
A page /cookies has cookies, which reach the engine's file at "cookies flush", as in the real one; FAKE_COOKIES=<file>
is such a file of a real Chromium to use instead. A page /churn gets new cookies all the time. As in LG's engine, a
commit that meets a reader's lock fails, and the engine then keeps its own lock for good."""
import json, os, random, re, shutil, socket, sqlite3, sys, threading, time
data = next(a.split('=', 1)[1] for a in sys.argv if a.startswith('--data='))
mode = os.environ.get('FAKE_MODE', 'aborted')
srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(1)
open(os.path.join(data, 'control.port'), 'w').write('%d 9' % srv.getsockname()[1])
c, _ = srv.accept(); f = c.makefile('rwb', buffering=0)
lock = threading.Lock()
def emit(s):
    with lock: f.write((s + '\n').encode())
def link(url):
    time.sleep(1.2)
    if mode in ('failed', 'both'): emit('failed -302 ' + url)
    if mode in ('aborted', 'both'): emit('aborted ' + url)
# the cookies linkredir.py's /cookies sets: host, name, value, encrypted, path, https only, seconds to live, partition.
# sid is in the form Chrome has written since 130 (the domain's SHA-256 first), old in the one before, lg as LG's engine of
# webOS 10 writes it: without the "v10". FAKE_SECURE=secure names the column as webOS 4 does
SID = bytes.fromhex('7631302bb01eebe40ccff8b9d3b700273158b01eee6bedeecab4de6dba0816a56b0038926600ef872108391f027332dc83d62b')
OLD = bytes.fromhex('7631301a2e2aad7c0d6d5d1652387d1b70faa4')
COOKIES = [('127.0.0.1', 'sid', '', SID, '/', 0, 9999, ''), ('127.0.0.1', 'old', '', OLD, '/', 0, 9999, ''),
           ('127.0.0.1', 'lg', '', OLD[3:], '/', 0, 9999, ''),
           ('127.0.0.1', 'deep', 'no', b'', '/other', 0, 9999, ''), ('127.0.0.1', 'late', 'no', b'', '/', 0, -9, ''),
           ('127.0.0.1', 'tls', 'no', b'', '/', 1, 9999, ''), ('127.0.0.1', 'framed', 'no', b'', '/', 0, 9999, 'https://a.b'),
           ('.0.0.1', 'parent', 'yes', b'', '/', 0, 9999, ''), ('.example.com', 'foreign', 'no', b'', '/', 0, 9999, ''),
           ('27.0.0.1', 'tail', 'no', b'', '/', 0, 9999, '')]
state = {'cookies': [], 'stuck': None}
state['stored'] = state['cookies']  # what is in the file stays until there is something new
writing = threading.Lock()
def store():
    with writing: write()
def write():
    if state['stuck']: return
    if state['stored'] is state['cookies']: return  # nothing new: the engine does not write
    state['stored'] = state['cookies']
    d = os.path.join(data, 'user-data'); os.makedirs(d, exist_ok=True); p = os.path.join(d, 'Cookies')
    if os.environ.get('FAKE_COOKIES') and state['cookies']:
        shutil.copyfile(os.environ['FAKE_COOKIES'], p); return
    db = sqlite3.connect(p, timeout=0, check_same_thread=False); db.execute('PRAGMA journal_mode=TRUNCATE')
    db.execute('CREATE TABLE IF NOT EXISTS cookies(creation_utc INTEGER, host_key TEXT, top_frame_site_key TEXT, name TEXT,'
               ' value TEXT, encrypted_value BLOB, path TEXT, expires_utc INTEGER, ' + os.environ.get('FAKE_SECURE', 'is_secure') + ' INTEGER,'
               ' source_scheme INTEGER, source_port INTEGER, has_cross_site_ancestor INTEGER,'
               ' UNIQUE(host_key, top_frame_site_key, has_cross_site_ancestor, name, path, source_scheme, source_port))')
    db.execute('DELETE FROM cookies')
    now = int((time.time() + 11644473600) * 1e6)
    for n, (h, k, v, e, pa, s, ttl, site) in enumerate(state['cookies']):
        db.execute('INSERT INTO cookies VALUES(?,?,?,?,?,?,?,?,?,2,443,1)', (n, h, site, k, v, e, pa, now + ttl * 1000000, s))
    try:
        db.commit(); db.close()
    except sqlite3.OperationalError as e:
        state['stuck'] = db; print('fakecbe: STUCK', e, flush=True)
def churn():
    n = 0
    while state['cookies'] or not n:
        n += 1
        state['cookies'] = [('127.0.0.1', k, str(n), b'', '/', 0, 9999, '') for k in 'ab'] + \
                           [('.example.com', 'fill%d' % i, 'x' * 1500, b'', '/', 0, 9999, '') for i in range(100)]
        store(); time.sleep(random.uniform(0.001, 0.03))
def ask(i, name, val):  # a page's call into the app, answered by "ret <i> <value>"
    emit('call %d %s %s' % (i, name, json.dumps(val)))
    while i not in rets: time.sleep(0.01)
    return json.loads(rets[i] or 'null')
def dialogs(js):  # case 6: what the page's alert, confirm and prompt do in CbeEngine's script
    ask(901, '__dlg', {'t': 0, 'm': 'a', 'd': ''})
    yes = ask(902, '__dlg', {'t': 1, 'm': 'b', 'd': ''}).get('ok')
    typed = ask(903, '__dlg', {'t': 2, 'm': 'c', 'd': 'd'}).get('s')
    n = int(re.search(r'i:(\d+),v:r', js).group(1))
    emit('call 904 __jsr ' + json.dumps({'i': n, 'v': 'undefined %s %s' % (str(yes).lower(), typed)}))
def webos11():
    """a cookie of an earlier run as the engine of webOS 11 has it: encrypted with a key nobody has; the helper tells its value, a little later.
    The site also sets LAST again: the engine takes away the row it would have written itself, and no other"""
    p = os.path.join(data, 'user-data/Cookies')
    if not os.path.exists(p): return
    db = sqlite3.connect(p); r = db.execute("SELECT host_key, name, path, value FROM cookies WHERE name='SID' AND value<>''").fetchall()
    for h, n, pa, v in r: db.execute("UPDATE cookies SET value='', encrypted_value=? WHERE host_key=? AND name=?", (b'\x01' * ((32 + len(v)) // 16 * 16 + 16), h, n))
    n = [list(x) for x in db.execute("SELECT * FROM cookies WHERE name='LAST'")]
    db.execute("DELETE FROM cookies WHERE name='LAST' AND top_frame_site_key='' AND source_scheme=2 AND source_port=443 AND has_cross_site_ancestor=1")
    if n: db.execute("INSERT OR REPLACE INTO cookies VALUES(?,?,?,?,?,?,?,?,?,2,443,1)", n[0][:9])
    db.commit(); db.close()
    if r: threading.Timer(.4, lambda: open(os.path.join(data, 'user-data/atl-seen'), 'w').write(''.join('\t'.join(x) + '\n' for x in r))).start()
webos11()
rets = {}
ua = ''
for line in f:
    line = line.decode(errors='replace').rstrip('\n')
    cmd, _, arg = line.partition(' ')
    if cmd in ('js', 'addscript') and arg.startswith('"'): arg = json.loads(arg)
    print('fakecbe: cmd', cmd, arg[:600].replace('\n', ' '), flush=True)
    if cmd == 'cookies':
        if arg == 'clear':
            with writing: state['cookies'] = []
        threading.Timer(0.05, store).start()  # the engine writes on another thread, a little later
    if cmd == 'quit': store(); os._exit(0)
    if cmd == 'ua': ua = arg
    if cmd == 'ret':
        i, _, v = arg.partition(' '); rets[int(i)] = v
    if cmd == 'js' and "prompt('c'" in arg: threading.Thread(target=dialogs, args=(arg,)).start()
    if cmd == 'js' and 'location.replace(' in arg:
        u = json.loads(re.search(r'location\.replace\((".*?")\)', arg).group(1)); emit('started'); emit('finished ' + u)
    if cmd == 'js' and '/opened' in arg: emit('started'); emit('finished http://127.0.0.1:18765/opened')
    if cmd != 'load':
        continue
    if arg.endswith('/cookies'): state['cookies'] = COOKIES
    if '/signin/identifier' in arg and not os.path.exists(data + '/user-data/Cookies'): state['cookies'] = [('.google.com', 'NID', 'n', b'', '/', 1, 9999, '')]
    if arg.endswith('/churn'): threading.Thread(target=churn, daemon=True).start()
    emit('started')
    if arg.startswith('file://'):  # case 7: is the app's object there before the page's first script, after the doctype?
        h = open(arg[7:], encoding='utf-8').read(); i = [h.find(x) for x in ('<!DOCTYPE', '"LkApp"', "document.title='first=")]
        if i[2] >= 0: emit('title first=object hi CSS1Compat \u00e9' if 0 == i[0] < i[1] < i[2] else 'title order %s' % i)
    if arg.endswith('/ua'): emit('title ua=' + (ua or 'engine'))
    emit('finished ' + arg); emit('progress 1.00')
    if arg.startswith('file://'):
        m = re.search(r"location\.href='([^']+)'", open(arg[7:], errors='replace').read())
        if m: threading.Thread(target=link, args=(m.group(1),)).start()
    elif '/redir' in arg:
        threading.Thread(target=link, args=('atltest://redirect?code=2&state=s2',)).start()
