#!/usr/bin/env python3
"""fakerootd.py SOCKET LOG: a stand-in for the root helper's sign-in (native/atlvdec/rootd.c): the browser's cookie file
before the sign-in, with the session, and, once the app has said "end", as it is when the browser has closed."""
import array, os, socket, sqlite3, sys, time
s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET); s.bind(sys.argv[1]); s.listen(4)
def cookies(c, *names):
    p = sys.argv[1] + '.db'; os.path.exists(p) and os.unlink(p)
    db = sqlite3.connect(p); now = int((time.time() + 11644473600) * 1e6)
    db.execute('CREATE TABLE cookies(creation_utc INTEGER, host_key TEXT, top_frame_site_key TEXT, name TEXT, value TEXT,'
               ' encrypted_value BLOB, path TEXT, expires_utc INTEGER, is_secure INTEGER)')
    for i, n in enumerate(names): db.execute("INSERT INTO cookies VALUES(?,'.google.com','',?,'new',X'','/',?,1)", (now + i, n, now + 10**10))
    db.commit(); db.close(); f = open(p, 'rb')
    c.sendmsg([bytes(4)], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', [f.fileno()]))])
while True:
    c, _ = s.accept(); m = c.recv(5000).decode()
    if m.startswith('browser '):
        cookies(c, 'NID'); time.sleep(.3); cookies(c, 'NID', 'SID'); m += ' ' + c.recv(9).decode(); cookies(c, 'NID', 'SID', 'LAST')
        open(sys.argv[2], 'a').write(m + '\n')
    c.close()
