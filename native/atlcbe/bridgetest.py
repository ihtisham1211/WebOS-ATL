#!/usr/bin/env python3
"""Bench test for atlcbe's JavaScript bridge (bridge_thread in atlcbe.cc) and for the moments it has the engine
store its cookies, no TV or web engine needed.

  python3 native/atlcbe/bridgetest.py      (Linux, builds with the host g++; elsewhere, from the repo's root:
  docker run --rm -v "$PWD":/w:ro gcc:15 python3 /w/native/atlcbe/bridgetest.py)

Runs the real bridge and control socket, with this script as the page and as ATL: a connection closed without a
whole request makes no call, and the calls before and after it are answered."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = """#include "%s/atlcbe.cc"
unsigned now(int (*f)(void*), void* p) { f(p); return 1; }
unsigned later(unsigned ms, int (*f)(void*), void* p) { usleep(ms * 1000); f(p); return 1; }
int main(int argc, char** argv) {
  signal(SIGPIPE, SIG_IGN);  // as Chromium does
  if (argc > 2) {  // cookies: which orders reach the engine
    static char view;
    g_view = &view;
    E.profile = []() -> void* { return &view; };
    E.profile_flush = [](void*) { puts("flush"); fflush(stdout); };
    E.load_url = [](void*, const S&) {};
    E.focus = E.visible = [](void*, bool) {};
    E.g_idle_add = now;
    E.g_timeout_add = later;
    S url("https://a.b/");
    if (!strcmp(argv[2], "finished")) h_finished(nullptr, &url);
    else if (!strcmp(argv[2], "netlog")) {  // the engine's log on stdin
      O.data = argv[3];
      cookies_read();
      netlog_reader((void*)0);
      cookies_write();
    } else if (!strcmp(argv[2], "parent")) { g_parent = getppid(); parent_watch(nullptr); }
    else run_cmd(strdup(argv[2]));
    puts("still here");
    return 0;
  }
  O.sock = argv[1];
  printf("%%d\\n", start_bridge());
  fflush(stdout);
  client_thread(nullptr);
}
"""


def main():
    with tempfile.TemporaryDirectory(prefix="bridgetest-") as tmp:
        exe, sock = os.path.join(tmp, "bridge"), os.path.join(tmp, "s")
        subprocess.run(["g++", "-std=gnu++11", "-O2", "-Wall", "-x", "c++", "-", "-o", exe, "-ldl", "-lpthread"],
                       input=MAIN % HERE, text=True, check=True)
        bad = 0
        for what, want in (("finished", "flush still here"), ("hide", "flush still here"), ("quit", "flush"), ("parent", "flush")):
            # parent: the shell that started it ends, as an app does
            got = " ".join(subprocess.run(["sh", "-c", '"$0" "$1" "$2" & sleep 0.5' if what == "parent" else '"$0" "$1" "$2"; :', exe, sock, what],
                                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=20).stdout.split("\n")).strip()
            print("%s cookies at %s: %s" % ("ok  " if got == want else "FAIL", what, got or "not stored"))
            bad += got != want
        os.mkdir(tmp + "/user-data")
        seen = tmp + "/user-data/atl-seen"
        with open(seen, "w") as f:
            f.write("old.a\tk\t/\tkept\n.a.b\tgone\t/\tx\n")
        def ev(name, value, **more):
            return '{"params":%s,"phase":0,"type":9},\n' % json.dumps(dict({"domain": ".a.b", "is_persistent": True, "name": name, "path": "/", "sync_requested": True, "value": value}, **more), separators=(",", ":"))
        log = (ev("sid", "one") + ev("sid", 'two "q" \u00e9<=') + ev("gone", "x", deletion_cause="explicit") + ev("tab", "a\tb") + ev("empty", "") +
               '{"params":{"headers":["Set-Cookie: \\"sync_requested\\":1,\\"domain\\":\\"evil\\""]},"type":3},\n')
        subprocess.run([exe, sock, "netlog", tmp], input=log.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        got = open(seen, encoding="utf-8").read()
        ok = got == '.a.b\tempty\t/\t\n.a.b\tsid\t/\ttwo "q" \u00e9<=\nold.a\tk\t/\tkept\n' and os.stat(seen).st_mode & 0o777 == 0o600
        print("%s cookies from the engine's log%s" % ("ok  " if ok else "FAIL", "" if ok else ": " + repr(got)))
        if bad or not ok:
            return 1
        p = subprocess.Popen([exe, sock], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            return run(int(p.stdout.readline()), sock)
        finally:
            p.kill()
            p.wait()


def run(port, sock):
    atl = socket.socket(socket.AF_UNIX)
    atl.settimeout(10)
    for _ in range(100):
        if not atl.connect_ex(sock):
            break
        time.sleep(0.05)
    events = atl.makefile("r")
    assert events.readline() == "ready\n"
    fails = []

    def page(data):
        c = socket.create_connection(("127.0.0.1", port), 10)
        c.sendall(data)
        return c

    def call(name):
        """a page's call of name: the events up to it; ATL answers each call with its name"""
        body = '["%s"]' % name
        c = page(("POST /call/%s HTTP/1.1\r\nContent-Length: %d\r\n\r\n%s" % (name, len(body), body)).encode())
        seen = []
        while not seen or seen[-1] != "%s %s" % (name, body):
            _, i, what = events.readline().rstrip("\n").split(" ", 2)
            atl.sendall(("ret %s %s\n" % (i, what.split()[0])).encode())
            seen.append(what)
        answer = c.makefile("rb").read().split(b"\r\n\r\n", 1)[1].decode()
        c.close()
        return seen, answer

    def check(name, got, want):
        print("ok   " + name if got == want else "FAIL %s: %s, expected %s" % (name, got, want))
        if got != want:
            fails.append(name)

    # the bridge takes one connection after the other: the next call's events hold whatever the closed one caused
    check("a call", call("one"), (['one ["one"]'], "one"))
    page(b"").close()
    check("a connection closed without a request makes no call", call("two"), (['two ["two"]'], "two"))
    page(b"POST /call/cut HTTP/1.1\r\n").close()
    check("a connection closed within the headers makes no call", call("three"), (['three ["three"]'], "three"))
    page(b'POST /call/pay HTTP/1.1\r\nContent-Length: 20\r\n\r\n["half').close()
    check("a connection closed within the body makes no call", call("four"), (['four ["four"]'], "four"))
    print("PASS" if not fails else "FAIL (%d)" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
