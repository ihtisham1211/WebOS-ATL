#!/usr/bin/env python3
"""Test of rootd.c, as root on any Linux machine: who gets which descriptor, the CPU governor, and its end with the app.
Files stand in for the devices (/dev/bus/usb/250, /dev/input/event25x: made and removed here)."""
import array, ctypes, os, signal, socket, struct, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
UID = 12345
failed = []


def check(name, ok, detail=""):
    print("ok  " if ok else "FAIL", name, detail)
    ok or failed.append(name)


def ask(sock, path, uid=UID):
    """(reply, content of the descriptor) as another user gets it"""
    r, w = os.pipe()
    if os.fork() == 0:
        os.setgid(uid), os.setuid(uid)
        out = b"no reply"
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            s.connect(sock), s.send(path.encode())
            m, anc, _, _ = s.recvmsg(4, socket.CMSG_SPACE(4))
            if m:
                out = b"%d" % struct.unpack("i", m)[0]
            for _, _, d in anc:
                out += b" fd " + os.pread(array.array("i", d)[0], 2, 0).hex().encode()
        except OSError as e:
            out = str(e).encode()
        os.write(w, out)
        os._exit(0)
    os.wait(), os.close(w)
    return os.read(r, 99).decode()


def usb(cls, *interfaces):  # an interface: its class, or (class, subclass, protocol)
    interfaces = [c if isinstance(c, tuple) else (c, 0, 0) for c in interfaces]
    return bytes([18, 1, 0, 2, cls, 0, 0, 64, 1, 2, 3, 4, 0, 0, 0, 0, 0, 1, 9, 2, 32, 0, 1, 1, 0, 128, 50]) + b"".join(bytes([9, 4, i, 0, 0, *c, 0]) for i, c in enumerate(interfaces))


def browse(sock, url, end):
    """the app's side of a sign-in: [cookie names of the log or an error, ...] until the browser has ended"""
    r, w = os.pipe()
    if os.fork() == 0:
        sys.excepthook = lambda *e: (print(*e, flush=True), os._exit(1))
        os.setgid(UID), os.setuid(UID)
        out = []
        s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        s.settimeout(20), s.connect(sock), s.send(b"browser " + url.encode())
        if end:  # the app goes away
            time.sleep(1.5), os.write(w, b"[]"), os._exit(0)
        while True:
            m, anc, _, _ = s.recvmsg(4, socket.CMSG_SPACE(4))
            if not m:
                break
            out.append(str(struct.unpack("i", m)[0]))
            for _, _, x in anc:
                out[-1:] = [l.split('"name":"')[1].split('"')[0] for l in os.pread(array.array("i", x)[0], 9999, 0).decode().split("\n") if l]
        os.write(w, repr(out).encode())
        os._exit(0)
    os.wait(), os.close(w)
    return eval(os.read(r, 9999).decode() or "['died']")


# the browser: says who it is and what it finds in its profile, stores a cookie, another one as it is closed
BROWSER = r"""
#include <dirent.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static volatile int stop;
static void on(int s) { stop = s; }
static FILE *net;
static void put(const char *s) { fprintf(net, "%070000d\n{\"params\":{\"x\":1}},\n{\"name\":\"%s\",\"sync_requested\":true},\n", 1, s); fflush(net); }
int main(int c, char **v) {
	unlink(OUT ".close"); FILE *f = fopen(OUT, "w"); int n = -2; DIR *d = opendir(P "/chrome");
	while (d && readdir(d)) n++;
	char q[200] = ""; FILE *s = fopen(B "/share/deeplink_app.json", "r"); if (s) { fgets(q, 200, s); fclose(s); }
	fprintf(f, "%d %d %d %s %s", getuid(), getgid(), n, c > 1 ? v[1] : "", q); fclose(f);
	if (c < 4 || strcmp(v[2], "--log-net-log=" P "/net") || strcmp(v[3], "--net-log-capture-mode=IncludeSensitive")) { puts("the user's"); net = fopen("/dev/null", "w"); }
	else net = fopen(v[2] + 14, "w");
	signal(SIGTERM, on); put("first"); if (!access(OUT ".sid", F_OK)) { fputs("{\"domain\":\".google.com\",\"name\":\"SID\",\"sync_requested\":true},\n", net); fflush(net); }
	for (int i = 0; i < 100 && !stop && access(OUT ".close", F_OK); i++) usleep(100000);
	put("last"); return 0; }
"""

with tempfile.TemporaryDirectory() as d:
    os.chmod(d, 0o755)
    B, P = d + "/com.webos.app.browser", d + "/profile"
    os.makedirs(P + "/chrome/Default"), os.makedirs(B + "/share"), os.mkdir(d + "/out")
    open(B + "/share/deeplink_app.json", "w").write("LG's")
    open(P + "/chrome/Default/Cookies", "w").write("the user's own")
    for x in (P, P + "/chrome", P + "/chrome/Default", P + "/chrome/Default/Cookies", d + "/out"):
        os.chown(x, 5342, 5342)
    subprocess.run(["gcc", "-xc", "-", "-o", B + "/chrome", '-DB="%s"' % B, '-DP="%s"' % P, '-DOUT="%s/out/b"' % d], input=BROWSER.encode(), check=True)
    exe, gov = d + "/rootd", d + "/gov"
    open(d + "/main.c", "w").write('#include "%s/rootd.h"\n#include <stdarg.h>\n#include <stdio.h>\n#include <string.h>\n#include <unistd.h>\n'
        '/* EVIOCGBIT(EV_KEY): event250 has BTN_GAMEPAD, event251 the letter A, event252 every key (LG remote) */\n'
        'int fake_ioctl(int fd, unsigned long r, ...) { (void)r; va_list a; va_start(a, r); unsigned char *k = va_arg(a, unsigned char *); va_end(a);\n'
        'char l[40], p[99] = ""; snprintf(l, 40, "/proc/self/fd/%%d", fd); if (readlink(l, p, 98) < 0) return -1;\n'
        'if (strstr(p, "event252")) memset(k, 255, 0x2ff / 8); else if (strstr(p, "event250")) k[0x130 / 8] = 1; else k[30 / 8] = 64; return 0; }\n'
        'int main(int c, char **v) { return rootd_main(c, v); }\n' % HERE)
    subprocess.check_call(["gcc", "-Wall", "-Wextra", "-Werror", "-O2", "-U_TIME_BITS", "-U_FILE_OFFSET_BITS", "-DROOTD_TEST", "-Dioctl=fake_ioctl", '-DROOTD_CPU="%s"' % gov, '-DROOTD_SYS="%s/sys"' % d, '-DROOTD_BROWSER="%s/chrome"' % B, '-DROOTD_PROFILE="%s"' % P, '-DROOTD_LOG="%s/log"' % d, "-o", exe, d + "/main.c", HERE + "/rootd.c"])
    # the TV's screen state: luna-send prints what is written into the pipe, and ends with its stdin
    os.mkfifo(d + "/power")
    open(d + "/luna-send", "w").write('#!/bin/sh\necho "$@" >> %s/luna.args\ncase "$1" in -n) case "$*" in *closeBy*) touch %s/out/b.close;; *getForeground*) cat %s/front; exit;; esac; echo; exit;; esac\ncat <> %s/power &\ncat > /dev/null\nkill $!\necho end >> %s/luna.end\n' % (d, d, d, d, d))
    open(d + "/front", "w").write('{"returnValue":true,"appId":""}')
    os.chmod(d + "/luna-send", 0o755)
    os.environ["PATH"] = d + ":" + os.environ["PATH"]
    open(gov, "w").write("ondemand")  # a file is not cut by a shorter write as sysfs is: compared by its start
    bus = "/dev/bus/usb/250"
    os.makedirs(bus)
    os.makedirs("/dev/input", exist_ok=True)
    pads = ["/dev/input/event250", "/dev/input/event251", "/dev/input/event252"]
    try:
        for f in pads:
            open(f, "x").write("pad")
            os.chmod(f, 0o600)
        for n, b in ((1, usb(0, 14, 1)), (2, usb(0, 8)), (3, usb(9, 9)), (4, usb(0, 255, 8)), (5, b"short"),
                     (7, usb(0xef, 0xe0, 0xe0, 0xe0, 255)), (8, usb(0, 255)), (9, usb(0, (3, 1, 1))), (10, usb(0, 255)), (11, usb(0, (3, 1, 2)))):
            open(bus + "/%03d" % n, "wb").write(b)
            os.chmod(bus + "/%03d" % n, 0o600)
        os.symlink("/etc/shadow", bus + "/006")
        for n, sub in ((8, "net/wlan0"), (10, "bluetooth/hci0"), (1, "video4linux/video0")):  # what the kernel made of them
            os.makedirs(d + "/sys/189:%d/1-1:1.0/%s" % (249 * 128 + n - 1, sub))
        app = subprocess.Popen(["sleep", "60"], preexec_fn=lambda: os.setuid(UID))
        time.sleep(.2)
        sock = d + "/s"
        check("no process of that user: ends", subprocess.call([exe, "--rootd", sock, str(UID + 1), str(app.pid), "1"]) == 2)
        check("without root: ends", subprocess.call([exe, "--rootd", sock, str(UID), str(app.pid), "1"], preexec_fn=lambda: os.setuid(UID)) == 2)
        off = subprocess.Popen([exe, "--rootd", sock, str(UID), str(app.pid), "0"])
        time.sleep(.5)
        check("USB not turned on: refused", ask(sock, bus + "/001") == "-13", ask(sock, bus + "/001"))
        off.terminate(), off.wait()
        p = subprocess.Popen([exe, "--rootd", sock, str(UID), str(app.pid), "1"])
        time.sleep(.5)
        check("the app has priority", os.getpriority(os.PRIO_PROCESS, app.pid) == -5)
        check("the CPU runs fast", open(gov).read().startswith("performance"))
        for state, more, dark in (("Active", "", False), ("Screen Saver", "", True), ("Active", ', "processing": "Request Screen Saver"', False), ("Screen Off", "", True), ("Active", "", False), ("Screen Saver", "", True)):
            with open(d + "/power", "w") as f:
                f.write('{ "state": "%s"%s, "returnValue": true }\n' % (state, more))
            time.sleep(.3)
            check("screen %s%s: dark %s" % (state, more, dark), os.path.exists(sock + ".dark") == dark)
        check("webcam", ask(sock, bus + "/001") == "0 fd 1201", ask(sock, bus + "/001"))
        check("game controller", ask(sock, "/dev/input/event250") == "0 fd 7061", ask(sock, "/dev/input/event250"))
        check("keyboard: refused", ask(sock, "/dev/input/event251") == "-13", ask(sock, "/dev/input/event251"))
        check("the TV's remote: refused", ask(sock, "/dev/input/event252") == "-13", ask(sock, "/dev/input/event252"))
        for name, path in (("drive", "/002"), ("hub", "/003"), ("a drive in a composite device", "/004"), ("no descriptors", "/005"),
                           ("the TV's Wi-Fi and Bluetooth (OLED83C6)", "/007"), ("Wi-Fi of class ff", "/008"), ("a keyboard", "/009"), ("Bluetooth of class ff", "/010")):
            check(name + ": refused", ask(sock, bus + path) == "-13", ask(sock, bus + path))
        check("mouse", ask(sock, bus + "/011") == "0 fd 1201", ask(sock, bus + "/011"))
        check("link: refused", ask(sock, bus + "/006") == "-40", ask(sock, bus + "/006"))
        for path in ("/etc/shadow", "/dev/bus/usb/250/001/../../../../../etc/shadow", "/dev/bus/usb/250/1", " /dev/input/event1", "/dev/input/event1x", "/dev/input/mouse0", "/dev/mem", "x" * 63):
            check("path %.45s: refused" % path, ask(sock, path) == "-13", ask(sock, path))
        check("another user: no answer", ask(sock, bus + "/001", UID + 1) in ("no reply", "[Errno 104] Connection reset by peer", "[Errno 32] Broken pipe"), ask(sock, bus + "/001", UID + 1))
        check("still there", ask(sock, bus + "/001") == "0 fd 1201")
        url = "https://accounts.google.com/ServiceLogin?continue=x"
        threading.Timer(2.5, lambda: open(d + "/out/b.close", "w").close()).start()  # the user closes it
        got = browse(sock, url, False)
        check("sign-in: the cookies, with those of its end", got == ["first", "last"], got)
        b = open(d + "/out/b").read()
        check("the browser: its own user, an empty profile, the address", b.startswith("5342 5342 0 {") and '"target":"%s"' % url in b, b)
        check("it does not ask for the TV's apps; LG's file is as before", '_popup":"off"' in b and open(B + "/share/deeplink_app.json").read() == "LG's", b)
        check("the user's own profile is as before", open(P + "/chrome/Default/Cookies").read() == "the user's own" and os.listdir(P) == ["chrome"])
        time.sleep(.5)
        check("the app comes back", "applicationManager/launch" in open(d + "/luna.args").read(), open(d + "/luna.args").read())
        check("nothing is mounted", P not in open("/proc/mounts").read())
        for u in ("http://a/", "file:///etc/shadow", 'https://a/","x":"', "https://a/\\", "https://a/ b", "https://a/\n"):
            check("address %r: refused" % u, browse(sock, u, False) == ["-22"], browse(sock, u, False))
        mine = subprocess.Popen([B + "/chrome"], user=5342)  # the user's own runs: closed as the user closes it
        time.sleep(.5)
        threading.Thread(target=mine.wait).start()
        threading.Timer(2.5, lambda: open(d + "/out/b.close", "w").close()).start()  # the user closes it
        got = browse(sock, url, False)
        check("the user's own browser is closed first, in the normal way", mine.returncode == 0 and got == ["first", "last"], (mine.returncode, got))
        def fronts(*ids):  # what is in front, 3 s each
            for i in ids:
                open(d + "/front.new", "w").write('{"returnValue":true, "appId":"%s","windowId":""}' % i)
                os.rename(d + "/front.new", d + "/front"), time.sleep(3)
        for name, ids, want in (("Home in the browser ends it, and the app does not come back", ("com.webos.app.browser", "com.webos.app.home", "com.webos.app.home"), ["first", "last", "-125"]),
                                ("the app opened again ends it", ("com.webos.app.browser", "tmp", "tmp"), ["first", "last"])):
            time.sleep(.5)  # the sign-in before has called the app back by then
            open(d + "/luna.args", "w").close()
            threading.Thread(target=fronts, args=ids).start()
            t0 = time.time()
            got = browse(sock, url, False)
            time.sleep(.5)
            back = "applicationManager/launch" in open(d + "/luna.args").read()
            check(name, got == want and 5 < time.time() - t0 < 9.5 and back == (len(want) == 2), (got, back, time.time() - t0))
            time.sleep(1)
        def opened(*sites):  # what webOS logs, a second for each
            for i in sites:
                time.sleep(1)
                open(d + "/log", "a").write('T user.info chrome [] com.webos.app.browser NL_URL_OPEN {"url":"%s","visible":"%s"} \n' % i)
        opened(("old.example.com", "true"))  # before this sign-in
        threading.Thread(target=opened, args=(("accounts.google.com", "true"), ("gds.google.com", "true"), ("accounts.youtube.com", "true"), ("music.example.com", "false"), ("music.example.com", "true"))).start()
        t0 = time.time()
        got = browse(sock, url, False)
        check("over once a page is not Google's: half a minute before the browser stores its cookies", got == ["first", "last"] and 5.5 < time.time() - t0 < 8, (got, time.time() - t0))
        time.sleep(1)  # the last one has ended
        open(d + "/out/b.sid", "w").close()
        t0 = time.time()
        got2 = browse(sock, url, False)
        os.remove(d + "/out/b.sid")
        check("over ten seconds after the session is there, whatever webOS logs", got2 == ["first", "SID", "last"] and 9 < time.time() - t0 < 12, (got2, time.time() - t0))
        threading.Thread(target=fronts, args=("other", "com.webos.app.browser", "com.webos.app.screensaver", "")).start()
        got = browse(sock, url, False)
        check("not before the browser is there, nor by the screen saver", got == ["first", "last"], got)
        t0 = time.time()
        browse(sock, url, True)
        time.sleep(1.5)
        check("the app is gone: so is the browser", subprocess.run(["pgrep", "-f", B + "/chrome"], stdout=subprocess.DEVNULL).returncode == 1)
        check("still there after a sign-in", ask(sock, bus + "/001") == "0 fd 1201")
        app2 = subprocess.Popen(["sleep", "60"], preexec_fn=lambda: os.setuid(UID))
        time.sleep(.2)
        p2 = subprocess.Popen([exe, "--rootd", sock, str(UID), str(app2.pid), "1"])  # opened again before the first has ended
        time.sleep(.5)
        app.kill(), app.wait()
        try:
            p.wait(4)
        except subprocess.TimeoutExpired:
            p.kill()
        check("ends with the app", p.returncode == 0)
        time.sleep(1.5)
        check("the CPU still runs fast for the second app", open(gov).read().startswith("performance"), open(gov).read())
        check("the next start's helper still answers", ask(sock, bus + "/001") == "0 fd 1201", ask(sock, bus + "/001"))
        app2.kill(), app2.wait(), p2.wait(4)
        time.sleep(.5)
        check("nothing stays", not os.path.exists(sock) and not os.path.exists(sock + ".dark"))
        check("luna-send has ended", open(d + "/luna.end").read().count("end") >= 3, open(d + "/luna.end").read())
        check("the CPU as before", open(gov).read().startswith("ondemand"), open(gov).read())
    finally:
        for f in os.listdir(bus):
            os.unlink(bus + "/" + f)
        os.rmdir(bus)
        for f in pads:
            os.path.exists(f) and os.unlink(f)
print("PASS" if not failed else "FAIL: " + ", ".join(failed))
sys.exit(bool(failed))
