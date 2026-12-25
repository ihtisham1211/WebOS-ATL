#!/usr/bin/env python3
"""Bench test for what happens around a video in atlvdec's Mode B, against the stub pipelines (no TV needed): a next
video whose sound the loaded pipeline does not take, its pause, a close and a hidden view while the Load waits for the
audio track, HDR after SDR, and a Load that is refused after the client's OPEN was answered.

  python3 native/atlvdec/switchtest.py     (Linux; builds the helper with the host gcc, takes about 50 s)"""
import glob
import os
import struct
import subprocess
import sys
import tempfile
import time

import avbtest as T

FRAME_US = 41667
B = 100_000_000  # the second video's timestamps


class Helper:
    def __init__(self, exe, **env):
        self.tmp = tempfile.mkdtemp(prefix="switchtest-")
        self.sock = self.tmp + "/v"
        with open(self.tmp + "/winid", "w") as f:
            f.write("stub_window_1\n")
        env = dict(os.environ, APPID="io.github.sarahahzub.webosatl.app.test", ATLVDEC_WINID_FILE=self.tmp + "/winid",
                   ATLVDEC_SDL="0", ATLVDEC_EARLY="0", SFSTUB_LOG=self.tmp + "/p.log", **env)
        self.p = subprocess.Popen([exe, self.sock], env=env, stderr=open(self.tmp + "/err", "w"))

    def open(self, codec=1, flags=3, hdr=False):
        s = T.connect(self.sock)
        o = struct.pack("<IIIII8B", codec, 1920, 1080, flags, 24000, 16 if hdr else 1, 9 if hdr else 1, 9 if hdr else 1, 0, hdr, hdr, 0, 0)
        T.send(s, T.AVD_OPEN, o + b"\0" * (56 - len(o)))
        assert T.result(s, 40)[0] == 0
        return s

    def track(self, cli, rate, ch=2):
        t = T.Track(cli)
        t.cmd("V " + self.sock)
        return t, t.cmd("O %d %d %d 1" % (rate, ch, rate // 4))

    def shown(self, lo, hi):
        try:
            return sum(1 for l in open(self.tmp + "/p.log") if l[0] == "P" and lo <= int(l.split()[1]) < hi)
        except OSError:
            return 0

    def log(self):
        return open(self.tmp + "/err").read()

    def region(self):
        return any(open(f).read().strip() for f in glob.glob(self.tmp + "/*.region"))

    def end(self):
        self.p.terminate()
        self.p.wait(5)


def play(s, base, first, n, t=None, late=0.0):
    """frames first..first+n-1 released in real time, 20 more fed ahead; the track's sound with them; late: how far the
    due times are behind, as after a start that took that much longer"""
    start, written = time.monotonic(), 0
    for k in range(n):
        i = first + k
        for j in (range(i, i + 20) if k == 0 and first == 0 else [i + 19]):
            T.send(s, T.AVD_FEED, T.au(base + j * FRAME_US, 0x65), base + j * FRAME_US)
        while t:
            w = int(t.cmd("W 1024 %d" % written))
            written += max(w, 0)
            if w < 1024:  # full: what plays meanwhile would make room for a few samples for ever
                break
        if t and k == 0:
            t.cmd("P")
        T.send(s, T.AVD_DUE, struct.pack("<q", time.monotonic_ns() + 20_000_000 - int(late * 1e9)), base + i * FRAME_US)
        time.sleep(max(0, start + (k + 1) / 24 - time.monotonic()))


failed = []


def check(name, ok, detail=""):
    print("ok  " if ok else "FAIL", name, detail)
    if not ok:
        failed.append(name)


def second_video(exe, cli, name, rate, ch):
    h = Helper(exe, ATLVDEC_SF_DEBUG="1")
    s = h.open()
    t, r = h.track(cli, 48000)
    assert r == "ok"
    play(s, 0, 0, 48, t)
    t.cmd("S"), t.cmd("F"), t.close()
    T.send(s, T.AVD_CLOSE), s.close()
    time.sleep(.4)
    s = h.open()
    t = None
    if rate:
        t, r = h.track(cli, rate, ch)
        assert r == "no"
    play(s, B, 0, 72)
    a = h.shown(B, 2 * B)
    check("second video, %s: shown" % name, a >= 45, "%d of 72" % a)
    if name == "44.1 kHz":
        time.sleep(1)
        b = h.shown(B, 2 * B)
        time.sleep(1.5)
        check("paused: held", h.shown(B, 2 * B) == b <= 82, "%d shown of 72 released" % b)
        play(s, B, 72, 192)
        time.sleep(.3)
        check("resumed", h.shown(B, 2 * B) >= 250, "%d of 264" % h.shown(B, 2 * B))
        last = [float(l.split(": error ")[1].split()[0]) for l in h.log().splitlines() if ": error " in l][-24:]
        check("in step with its sound on ALSA", max(map(abs, last)) <= 60, "%.0f ms off at most" % max(map(abs, last)))
    if name == "mono":  # paused while it still catches up with its due times (from about 2.4 s on), and gone on
        time.sleep(1)
        T.send(s, T.AVD_CLOSE), s.close()
        time.sleep(.3)
        s = h.open()
        play(s, 2 * B, 0, 66, late=.9)
        time.sleep(1)
        play(s, 2 * B, 66, 150)
        time.sleep(.3)
        n = h.shown(2 * B + 68 * FRAME_US, 3 * B)
        check("paused while it catches up: goes on", n >= 130, "%d of 148" % n)
    h.end()


with tempfile.TemporaryDirectory() as out:
    exe, cli = T.build(out)
    for case in (("44.1 kHz", 44100, 2), ("mono", 48000, 1), ("no sound", 0, 0)):
        second_video(exe, cli, *case)

    # sound that goes on after a gap while no frame is there: the pipeline waits, the helper's clock must not run on
    h = Helper(exe)
    s = h.open()
    t, r = h.track(cli, 48000)
    play(s, 0, 0, 24, t)
    time.sleep(1.2)
    n = 48000 * 2
    for k in range(12):
        t.cmd("W 4800 %d" % (n + 4800 * k))
        time.sleep(.1)
    t.cmd("S")
    time.sleep(.3)
    held = [float(l.split("held at ")[1].split()[0]) for l in h.log().splitlines() if "clock held at" in l]
    check("sound without a frame: the clock waits", len(held) >= 2 and max(held) - held[0] < .1, str(held))
    h.end()

    h = Helper(exe)  # closed / hidden while the Load waits for the audio track
    s = h.open()
    T.send(s, T.AVD_AREA, struct.pack("<4i", 0, 0, 1920, 1080))
    time.sleep(.4)
    T.send(s, T.AVD_CLOSE), s.close()
    time.sleep(3)
    check("closed before the Load: no hole", not h.region() and "Load {" not in h.log())
    s = h.open()
    T.send(s, T.AVD_AREA, struct.pack("<4i", 0, 0, 1920, 1080))
    time.sleep(.3)
    T.send(s, T.AVD_AREA, struct.pack("<4i", 0, 0, 0, 0))
    time.sleep(3)
    check("hidden before the Load: no hole", not h.region() and "Load {" in h.log())
    h.end()

    h = Helper(exe)
    s = h.open(codec=2, flags=1)
    play(s, 0, 0, 12)
    T.send(s, T.AVD_CLOSE), s.close()
    time.sleep(.3)
    s = h.open(codec=2, flags=1, hdr=True)
    time.sleep(.5)
    check("HDR10 after SDR: its own Load", "setHdrInfo {" in h.log())
    h.end()

    h = Helper(exe, SFSTUB_NO_LOAD="1")
    s = h.open()
    play(s, 0, 0, 120)
    T.send(s, T.AVD_CLOSE), s.close()
    time.sleep(3.5)
    fed = [l for l in h.log().splitlines() if "NDL_DirectMediaUnload" in l]
    n = int(fed[-1].split("(fed ")[1].split(",")[0]) if fed else 0
    check("Load refused after the OPEN: NDL shows it", 110 <= n <= 125, "%d AUs for 120 released frames" % n)
    h.end()
    h = Helper(exe, SFSTUB_NO_LOAD="pcm")
    s = h.open()
    t, r = h.track(cli, 48000)
    try:
        play(s, 0, 0, 72)
        T.send(s, T.AVD_CLOSE), s.close()
    except OSError:
        pass  # the helper is gone
    time.sleep(3.5)
    fed = [l for l in h.log().splitlines() if "NDL_DirectMediaUnload" in l]
    n = int(fed[-1].split("(fed ")[1].split(",")[0]) if fed else 0
    check("Load with the sound refused: NDL shows it, the sound on ALSA", r == "no" and 62 <= n <= 77 and h.p.poll() is None,
          "%d AUs for 72 released frames, track %s, helper %s" % (n, r, h.p.poll()))
    if h.p.poll() is None:
        h.end()
print("PASS" if not failed else "FAIL: " + ", ".join(failed))
sys.exit(bool(failed))
