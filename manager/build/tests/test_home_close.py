#!/usr/bin/env python3
"""xdgshim's window rule (manager/xdgshim/proxy.c home_check): a window hidden by Home closes its app, but not while the app
waits for the TV's browser (<shown>.away); <shown>.front brings the window back."""
import subprocess, tempfile
from pathlib import Path

SHIM = Path(__file__).resolve().parents[2] / "xdgshim"
TEST = r"""
#include "proxy.c"
#include <assert.h>
static int app, tv;
static void file(const char *end, int make) {
	char p[600]; snprintf(p, sizeof p, "%s.%s", cfg.shown_path, end);
	if (make) fclose(fopen(p, "w")); else unlink(p);
}
/* seconds pass: what the app and the TV are sent then, as object << 8 | request, 0 for nothing */
static void run(double s, uint32_t *to_app, uint32_t *to_tv) {
	uint32_t m[16] = {0};
	*to_app = *to_tv = 0;
	for (double e = now_s() + s; now_s() < e; usleep(20000)) {
		home_check();
		if (recv(app, m, sizeof m, MSG_DONTWAIT) > 0) *to_app = m[0] << 8 | (m[1] & 255);
		if (recv(tv, m, sizeof m, MSG_DONTWAIT) > 0) *to_tv = m[0] << 8 | (m[1] & 255), assert(m[2] == WL_WEBOS_SHELL_SURFACE_STATE_FULLSCREEN);
	}
}
int main(int c, char **v) {
	(void)c;
	int a[2], b[2]; uint32_t x, y;
	assert(!socketpair(AF_UNIX, SOCK_STREAM, 0, a) && !socketpair(AF_UNIX, SOCK_STREAM, 0, b));
	cli.fd = a[0], app = a[1], srv.fd = b[0], tv = b[1];
	cfg.shown_path = v[1], cfg.home_close = .4, card_top = 7;
	const uint32_t CLOSE = 7 << 8 | XDG_TOPLEVEL_CLOSE, SHOW = 7 << 8 | WL_WEBOS_SHELL_SURFACE_SET_STATE;
	/* Home */
	home.obj = 7, home.since = now_s(); run(.8, &x, &y); assert(x == CLOSE && !y);
	/* the browser: stays, comes back once, and stays while the app still works on it */
	file("away", 1); home.closed_at = 0, home.since = now_s(); run(.9, &x, &y); assert(!x && !y);
	file("front", 1); run(.2, &x, &y); assert(!x && y == SHOW);
	run(.6, &x, &y); assert(!x && !y);
	/* shown: the next Home closes it as ever */
	home.since = 0; file("away", 0); run(.1, &x, &y); assert(!x && !y);
	home.since = now_s(); run(.8, &x, &y); assert(x == CLOSE && !y);
	/* the user went Home from the browser: no .front, the app closes */
	file("away", 1); home.closed_at = 0, home.since = now_s(); run(.6, &x, &y); assert(!x && !y);
	file("away", 0); run(.8, &x, &y); assert(x == CLOSE && !y);
	/* both at once: .front, then .away gone before it was seen */
	file("away", 1); home.closed_at = 0, home.since = now_s(); run(.2, &x, &y);
	file("front", 1); file("away", 0); run(.2, &x, &y); assert(!x && y == SHOW);
	/* a .front of a window that was never hidden does not bring it over Home */
	home.since = 0; file("front", 1); run(.1, &x, &y);
	home.since = now_s(); run(.8, &x, &y); assert(x == CLOSE && !y);
	return 0;
}
"""
with tempfile.TemporaryDirectory() as d:
    Path(d, "t.c").write_text(TEST)
    others = [str(f) for f in SHIM.glob("*.c") if f.name != "proxy.c"]
    subprocess.run(["gcc", "-Wall", "-Wextra", "-O2", "-I", str(SHIM), "-c", "-o", d + "/t.o", d + "/t.c"], check=True)
    for i, f in enumerate(others):
        subprocess.run(["gcc", "-O2", "-Dmain=shim_main", "-c", "-o", "%s/%d.o" % (d, i), f], check=True)
    subprocess.run("gcc -o t *.o -lm", shell=True, cwd=d, check=True)
    subprocess.run([d + "/t", d + "/shown"], check=True)
print("Home close checks passed")
