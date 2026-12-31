#!/usr/bin/env python3
"""fakerootd.py SOCKET LOG: a stand-in for the root helper's sign-in (native/atlvdec/rootd.c): the lines of the browser's log
that name cookies, in the order they were set and deleted."""
import array, json, os, socket, sys
s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET); s.bind(sys.argv[1]); s.listen(4)
def ev(name, value='new', **more):
    return '{"params":%s,"phase":0,"type":9},\n' % json.dumps(dict(dict(domain='.google.com', httponly=True, is_persistent=True, name=name, path='/',
        priority='HIGH', same_site='NO_RESTRICTION', secure=True, sync_requested=True, value=value), **more), separators=(',', ':'))
while True:
    c, _ = s.accept(); m = c.recv(5000).decode()
    if m.startswith('browser '):
        p = sys.argv[1] + '.net'
        open(p, 'w').write(ev('NID') + ev('SID', 'old') + ev('GONE') + ev('SID', 'old', deletion_cause='overwrite') + ev('SID') + ev('GONE', deletion_cause='explicit') + ev('LAST') + '{"params":{"doma')
        f = open(p, 'rb'); c.sendmsg([bytes(4)], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', [f.fileno()]))])
        open(sys.argv[2], 'a').write(m + '\n')
    c.close()
