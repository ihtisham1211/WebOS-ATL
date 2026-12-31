/* SPDX-License-Identifier: GPL-3.0-or-later */
/* rootd.c: what root adds on a rooted TV, for one app while it runs (bin/run --rootd <socket> <uid> <pid> <usb>). The launcher
 * starts it through Homebrew Channel (luna://org.webosbrew.hbchannel.service/exec); on a TV without root it never runs
 * and nothing changes.
 *   - Devices: webOS keeps /dev/bus/usb out of an app's jail and event nodes may be closed to its user. The app sends a
 *     path, root opens it and passes the descriptor back (runtime: src/api-impl-jni/device_open.c). Only game controllers
 *     (not keyboards or the remote) and, if the user turned "USB devices" on for the app (<usb> 1), USB
 *     devices that are no hubs, drives, keyboards or network and Bluetooth adapters; only to the app's own user.
 *   - Speed: the launcher and all it starts run at nice -5, and the CPU's and GPU's governor is "performance"; it is put back.
 *   - Screen: while the TV shows its screen saver or its picture is off (music), <socket>.dark exists: the app draws slowly.
 *   - Sign-in: Google takes no sign-in in an app's WebView, only in a browser. "browser <https URL>" opens the TV's own
 *     browser on an empty profile in memory, which only this browser sees, and passes its cookies to the app that asked.
 * Nothing stays: it ends with the app, installs nothing and changes no file of the system. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <grp.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/syscall.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <linux/input.h>

#include "rootd.h"

#ifndef ROOTD_SYS
#define ROOTD_SYS "/sys/dev/char"
#endif
#ifndef ROOTD_CPU
#define ROOTD_CPU "{/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_governor,/sys/class/devfreq/*{mali,gpu}*/governor}"
#endif
#ifndef ROOTD_BROWSER
#define ROOTD_BROWSER "{/mnt/otncabi,}/usr/palm/applications/com.webos.app.browser/chrome"
#define ROOTD_PROFILE "/mnt/lg/cache/webbrowser" /* the browser knows no other place */
#define ROOTD_LOG "/var/log/messages"
#endif

static int usb_on;
static pid_t app;
static volatile sig_atomic_t stop;
static void on_stop(int s) { (void)s; stop = 1; }

/* a game controller: it has a button of BTN_JOYSTICK..BTN_THUMBR, and no KEY_A: a keyboard, and LG's own nodes (the remote
 * "LGE RCU"), which claim every key there is */
static int is_pad(int fd)
{
	unsigned char k[KEY_CNT / 8 + 1] = {0};
	if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(k)), k) < 0)
		return 0;
	if (k[KEY_A / 8] & 1 << KEY_A % 8)
		return 0;
	return k[BTN_JOYSTICK / 8] | k[BTN_JOYSTICK / 8 + 1] | k[BTN_GAMEPAD / 8] | k[BTN_GAMEPAD / 8 + 1];
}

/* drives (raw writes under a mounted file system would destroy it), hubs, wireless */
static int class_closed(int c) { return c == 8 || c == 9 || c == 0xe0; }

/* a USB device an app may have. Not the TV's own Wi-Fi and Bluetooth, which is one too (OLED83C6: 043e:311c, interfaces
 * e0 e0 e0 ff): an app that takes it from its driver ends both. Others have only class ff: what the kernel made of
 * them tells. Not a keyboard: all that is typed. usbfs gives the descriptors as the file's content */
static int usb_ok(int fd, unsigned bus, unsigned dev)
{
	unsigned char d[4096];
	char net[128];
	glob_t g;
	ssize_t n = pread(fd, d, sizeof(d), 0);
	if (n < 18 || class_closed(d[4]))
		return 0;
	for (ssize_t i = 0; i + 1 < n && d[i] >= 2; i += d[i])
		if (d[i + 1] == 4 && i + 7 < n && (class_closed(d[i + 5]) || (d[i + 5] == 3 && d[i + 6] == 1 && d[i + 7] == 1)))
			return 0;
	snprintf(net, sizeof(net), ROOTD_SYS "/189:%u/*:*/{net,bluetooth}", (bus - 1) * 128 + dev - 1);
	int r = glob(net, GLOB_BRACE, NULL, &g);
	globfree(&g);
	return r == GLOB_NOMATCH;
}

static int open_device(const char *path)
{
	unsigned a, b;
	char want[40];
	int usb = 0;
	if (sscanf(path, "/dev/input/event%u", &a) == 1)
		snprintf(want, sizeof(want), "/dev/input/event%u", a);
	else if (usb_on && sscanf(path, "/dev/bus/usb/%3u/%3u", &a, &b) == 2)
		snprintf(want, sizeof(want), "/dev/bus/usb/%03u/%03u", a, b), usb = 1;
	else
		return -EACCES;
	if (strcmp(path, want)) /* nothing before, after or in between */
		return -EACCES;
	int fd = open(path, O_RDWR | O_CLOEXEC | O_NOFOLLOW);
	if (fd < 0)
		return -errno;
#ifndef ROOTD_TEST
	struct stat st;
	int ok = !fstat(fd, &st) && S_ISCHR(st.st_mode) && major(st.st_rdev) == (usb ? 189 : 13);
#else
	int ok = 1;
#endif
	if (!ok || !(usb ? usb_ok(fd, a, b) : is_pad(fd))) {
		close(fd);
		return -EACCES;
	}
	return fd;
}

/* 0 with the descriptor or -errno; false: nobody listens */
static int reply(int c, int rc, int fd)
{
	struct iovec io = {&rc, sizeof(rc)};
	union { struct cmsghdr h; char b[CMSG_SPACE(sizeof(int))]; } u;
	memset(&u, 0, sizeof(u));
	struct msghdr m = {.msg_iov = &io, .msg_iovlen = 1};
	if (fd >= 0) {
		m.msg_control = u.b, m.msg_controllen = sizeof(u.b);
		struct cmsghdr *h = CMSG_FIRSTHDR(&m);
		h->cmsg_level = SOL_SOCKET, h->cmsg_type = SCM_RIGHTS, h->cmsg_len = CMSG_LEN(sizeof(int));
		memcpy(CMSG_DATA(h), &fd, sizeof(int));
	}
	return sendmsg(c, &m, MSG_NOSIGNAL) > 0;
}

/* luna-send's output; it ends when *in closes */
static int luna(int once, const char *uri, const char *msg, int *to)
{
	int in[2], out[2];
	if (pipe2(in, O_CLOEXEC))
		return -1;
	if (pipe2(out, O_CLOEXEC)) {
		close(in[0]), close(in[1]);
		return -1;
	}
	pid_t p = fork();
	if (p == 0) {
		dup2(in[0], 0), dup2(out[1], 1);
		if (once)
			execlp("luna-send", "luna-send", "-n", "1", uri, msg, (char *)NULL);
		else
			execlp("luna-send", "luna-send", "-i", uri, msg, (char *)NULL);
		_exit(127);
	}
	close(in[0]), close(out[1]);
	if (p > 0) {
		*to = in[1];
		return out[0];
	}
	close(in[1]), close(out[0]);
	return -1;
}

/* one call, its answer waited for (3 s at most) */
static void luna_call(const char *uri, const char *msg)
{
	int in, out = luna(1, uri, msg, &in);
	struct pollfd p = {out, POLLIN, 0};
	if (out < 0)
		return;
	poll(&p, 1, 3000);
	close(in), close(out);
}

/* whether the TV's browser runs: it takes no second one */
static int browser_runs(void)
{
	static const char end[] = "/com.webos.app.browser/chrome";
	char exe[256];
	glob_t g;
	int found = 0;
	if (glob("/proc/[0-9]*/exe", 0, NULL, &g))
		return 0;
	for (size_t i = 0; i < g.gl_pathc && !found; i++) {
		ssize_t n = readlink(g.gl_pathv[i], exe, sizeof(exe) - 1);
		found = n >= (ssize_t)sizeof(end) - 1 && !memcmp(exe + n - (sizeof(end) - 1), end, sizeof(end) - 1);
	}
	globfree(&g);
	return found;
}

/* The browser's own log (--log-net-log) names each cookie as it is set or deleted, one event a line: those lines, for the app,
 * into out. Its cookie file has them up to half a minute later, and not at all when the browser is stopped. 1: signed in */
static int read_net(int net, int out)
{
	static char b[65536];
	static size_t n;
	static int skip; /* in a line that does not fit: no cookie */
	int yes = 0;
	ssize_t r;
	while ((r = read(net, b + n, sizeof(b) - 1 - n)) > 0) {
		char *l = b, *e;
		b[n += (size_t)r] = 0;
		for (; (e = memchr(l, '\n', n - (size_t)(l - b))); l = e + 1) {
			*e = 0;
			if (!skip && strstr(l, "\"sync_requested\":")) {
				*e = '\n';
				if (write(out, l, (size_t)(e - l) + 1) < 0)
					return -1;
				*e = 0;
				yes |= strstr(l, "\"name\":\"SID\"") && strstr(l, "\"domain\":\".google.com\"") && !strstr(l, "\"deletion_cause\":");
			}
			skip = 0;
		}
		n -= (size_t)(l - b);
		memmove(b, l, n);
		if (n == sizeof(b) - 1)
			n = 0, skip = 1;
	}
	return yes;
}

static long long now_ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

/* this app's id: the name of the folder it is installed in (ID/bin/run); "" if there is none */
static const char *app_id(void)
{
	static char exe[256];
	char *id = NULL;
	ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
	for (int i = 0; n > 0 && i < 3; i++) {
		exe[n] = 0;
		if (!(id = strrchr(exe, '/')))
			return "";
		n = id - exe;
	}
	return id ? id + 1 : "";
}

/* what is in front: 'b' the browser, 'a' this app, 'o' another one or Home, 0 not known. The screen saver is over it */
static int in_front(void)
{
	char b[1024], *id;
	size_t n = 0;
	ssize_t r;
	int in, out = luna(1, "luna://com.webos.applicationManager/getForegroundAppInfo", "{}", &in);
	struct pollfd p = {out, POLLIN, 0};
	if (out < 0)
		return 0;
	while (n < sizeof(b) - 1 && poll(&p, 1, 3000) > 0 && (r = read(out, b + n, sizeof(b) - 1 - n)) > 0)
		n += (size_t)r;
	b[n] = 0;
	close(in), close(out);
	if (!(id = strstr(b, "\"appId\"")) || !(id = strchr(id + 7, '"')))
		return 0;
	id[1 + strcspn(id + 1, "\"")] = 0;
	if (!*++id || strstr(id, "screensaver"))
		return 0;
	return !strcmp(id, "com.webos.app.browser") ? 'b' : !strcmp(id, app_id()) ? 'a' : 'o';
}

/* The browser shows a page that is not Google's: the sign-in is over. webOS logs the site of each page (its name only) */
static int signed_in(int log)
{
	static char b[8192];
	static size_t n;
	int yes = 0;
	ssize_t r;
	while ((r = read(log, b + n, sizeof(b) - 1 - n)) > 0) {
		char *l = b, *e, *u;
		b[n += (size_t)r] = 0;
		for (; (e = strchr(l, '\n')); l = e + 1) {
			*e = 0;
			if (!strstr(l, " com.webos.app.browser NL_URL_OPEN ") || !strstr(l, "\"visible\":\"true\"") || !(u = strstr(l, "\"url\":\"")))
				continue;
			u[7 + strcspn(u + 7, "\"")] = 0;
			u += 7;
			size_t k = strlen(u);
			yes |= strchr(u, '.') && strncmp(u, "accounts.", 9) && (k < 11 || strcmp(u + k - 11, ".google.com"));
		}
		n -= (size_t)(l - b);
		memmove(b, l, n);
		if (n == sizeof(b) - 1)
			n = 0;
	}
	return yes;
}

/* The TV's browser at url, until the sign-in is over, it is closed, the app hangs up or the user goes elsewhere (Home: -ECANCELED, else nothing
 * would show the app, which waits behind it, again); in a process of its own. The profile is a file system in
 * memory over the real one's folder, seen by this process and the browser only, and gone with them. */
static int browse(int c, const char *url)
{
	char arg[4600], dir[256];
	struct stat real, st;
	glob_t g;
	int n;
	for (const char *p = url; *p; p++)
		if (*p <= ' ' || *p > '~' || *p == '"' || *p == '\\')
			return -EINVAL;
	if (strncmp(url, "https://", 8))
		return -EINVAL;
	if (glob(ROOTD_BROWSER, GLOB_BRACE, NULL, &g) || strlen(g.gl_pathv[0]) >= sizeof(dir))
		return -ENOENT;
	const char *exe = g.gl_pathv[0];
	strcpy(dir, exe);
	*strrchr(dir, '/') = 0;
	if (stat(ROOTD_PROFILE "/chrome", &real) || !real.st_uid)
		return -ENOENT;
	if (browser_runs()) {
		luna_call("luna://com.webos.applicationManager/closeByAppId", "{\"id\":\"com.webos.app.browser\"}");
		for (n = 0; n < 50 && browser_runs(); n++)
			usleep(100000);
		if (n == 50)
			return -EBUSY;
	}
	if (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) ||
	    mount("atl", ROOTD_PROFILE, "tmpfs", MS_NOSUID | MS_NODEV, "size=96m,mode=0700"))
		return -errno;
	umask(077);
	if (stat(ROOTD_PROFILE, &st) || st.st_dev == real.st_dev || chown(ROOTD_PROFILE, real.st_uid, real.st_gid) ||
	    mkdir(ROOTD_PROFILE "/chrome", 0700) || chown(ROOTD_PROFILE "/chrome", real.st_uid, real.st_gid))
		return -EIO; /* never the user's own */
	/* it would ask at a page of a site that has an app on the TV whether to open that, and go away at either answer:
	 * LG's own switch, off in a copy that only this browser sees */
	static const char ask[] = "{\"enable_deeplink_app_popup\":\"off\",\"enable_deeplink_app_link\":\"off\",\"deeplink_app\":[]}\n";
	char sites[300];
	snprintf(sites, sizeof(sites), "%s/share/deeplink_app.json", dir);
	int f = open(ROOTD_PROFILE "/sites", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
	if (f >= 0 && !fchmod(f, 0644) && write(f, ask, sizeof(ask) - 1) == sizeof(ask) - 1 && mount(ROOTD_PROFILE "/sites", sites, NULL, MS_BIND, NULL))
		fprintf(stderr, "rootd: %s: %s\n", sites, strerror(errno));
	if (f >= 0)
		close(f);
	snprintf(arg, sizeof(arg), "{\"event\":\"launch\",\"reason\":\"undefined\",\"appId\":\"com.webos.app.browser\",\"parameters\":{\"target\":\"%s\"},"
	         "\"interfaceVersion\":2,\"interfaceMethod\":\"registerApp\",\"@system_native_app\":true}", url);
	int log = open(ROOTD_LOG, O_RDONLY | O_CLOEXEC);
	if (log >= 0)
		lseek(log, 0, SEEK_END);
	int net = -1, got = (int)syscall(SYS_memfd_create, "cookies", 1u /* MFD_CLOEXEC */);
	if (got < 0 || mkfifo(ROOTD_PROFILE "/net", 0600) || chown(ROOTD_PROFILE "/net", real.st_uid, real.st_gid) ||
	    (net = open(ROOTD_PROFILE "/net", O_RDWR | O_NONBLOCK | O_CLOEXEC)) < 0)
		return -EIO;
	signal(SIGCHLD, SIG_DFL);
	pid_t parent = getpid(), b = fork();
	if (b < 0)
		return -errno;
	if (b == 0) {
		static const char *const names[] = {"compositor", "video", "jailer", "wayland"};
		gid_t gr[5] = {real.st_uid};
		int k = 1;
		for (n = 0; n < 4; n++) {
			struct group *e = getgrnam(names[n]);
			if (e)
				gr[k++] = e->gr_gid;
		}
		char lib[1024];
		snprintf(lib, sizeof(lib), "/mnt/bsppart/bsp/lib:/mnt/bsppart/bsp/usr/lib:/mnt/license/usr/lib:/usr/lib:%s/lib", dir);
		if (setgroups((size_t)k, gr) || setgid(real.st_uid) || setuid(real.st_uid) || chdir(dir))
			_exit(127);
		prctl(PR_SET_PDEATHSIG, SIGTERM);
		if (getppid() != parent)
			_exit(127);
		int null = open("/dev/null", O_RDWR);
		dup2(null, 0), dup2(null, 1), dup2(null, 2); /* it writes the addresses it opens */
		clearenv();
		setenv("PATH", "/usr/bin:/bin:/usr/sbin:/sbin", 1), setenv("HOME", ROOTD_PROFILE, 1), setenv("LD_LIBRARY_PATH", lib, 1);
		setenv("XDG_RUNTIME_DIR", "/tmp/xdg", 1), setenv("XDG_DIR", "/tmp/xdg", 1), setenv("WAYLAND_DISPLAY", "wayland-0", 1);
		execl(exe, exe, arg, "--log-net-log=" ROOTD_PROFILE "/net", "--net-log-capture-mode=IncludeSensitive", (char *)NULL);
		_exit(127);
	}
	struct pollfd p[2] = {{c, POLLIN, 0}, {net, POLLIN, 0}};
	int front = 0, seen = 0, left = 0, over = 0, in = 0;
	long long tick = now_ms() + 500;
	for (n = 1; !stop && left < 2 && over < 3 && in < 20 && !waitpid(b, NULL, WNOHANG);) {
		long long wait = tick - now_ms();
		poll(p, 2, wait > 0 ? (int)wait : 0);
		if (p[0].revents) /* the app is gone */
			break;
		if (read_net(net, got) > 0 && !in)
			in = 1;
		if (now_ms() < tick)
			continue;
		tick += 500;
		if (over || (log >= 0 && signed_in(log))) /* a second for what the page itself sets */
			over++;
		if (in) /* ten seconds, should webOS not log the page */
			in++;
		if (n++ % 4)
			continue;
		front = in_front();
		seen |= front == 'b';
		left = seen && (front == 'a' || front == 'o') ? left + 1 : 0;
	}
	kill(b, SIGTERM);
	for (n = 0; n < 50 && !waitpid(b, NULL, WNOHANG); n++)
		read_net(net, got), usleep(100000);
	if (n == 50)
		kill(b, SIGKILL), waitpid(b, NULL, 0);
	read_net(net, got);
	reply(c, 0, got);
	return left == 2 && front == 'o' ? -ECANCELED : 0;
}

/* this app to the front again, for webOS; its window comes by itself (xdgshim) */
static void app_front(void)
{
	char msg[320];
	if (!*app_id())
		return;
	snprintf(msg, sizeof(msg), "{\"id\":\"%s\"}", app_id());
	luna_call("luna://com.webos.applicationManager/launch", msg);
}

/* one request: a path (one packet); the reply is an int32, 0 with the descriptor or -errno */
static void serve(int c, uid_t uid)
{
	struct ucred cr;
	socklen_t l = sizeof(cr);
	struct timeval tv = {1, 0};
	static char path[4200];
	static pid_t browser;
	setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	if (getsockopt(c, SOL_SOCKET, SO_PEERCRED, &cr, &l) || cr.uid != uid)
		return;
	ssize_t n = recv(c, path, sizeof(path) - 1, 0);
	if (n <= 0)
		return;
	path[n] = 0;
	if (!strncmp(path, "browser ", 8)) {
		if (browser > 0 && !kill(browser, 0))
			reply(c, -EBUSY, -1);
		else if (!(browser = fork())) {
			int rc = browse(c, path + 8);
			if (rc)
				reply(c, rc, -1);
			shutdown(c, SHUT_WR); /* closed with something of the app's unread, it would lose the last answers */
			struct pollfd p = {c, POLLIN, 0};
			while (poll(&p, 1, 2000) > 0 && recv(c, path, sizeof(path), 0) > 0)
				;
			close(c);
			if (!rc && !kill(app, 0))
				app_front();
			_exit(0);
		}
		return;
	}
	int fd = open_device(path), rc = fd < 0 ? fd : 0;
	reply(c, rc, fd);
	if (fd >= 0)
		close(fd);
}

static int rw(const char *path, char *buf, size_t n, const char *val)
{
	int fd = open(path, val ? O_WRONLY : O_RDONLY);
	if (fd < 0)
		return -1;
	ssize_t k = val ? write(fd, val, strlen(val)) : read(fd, buf, n - 1);
	close(fd);
	if (!val && k >= 0)
		buf[k] = 0, buf[strcspn(buf, "\n")] = 0;
	return k > 0 ? 0 : -1;
}

/* Called every second: when an app opens before the last one has closed, that one's helper puts the governor back while
 * this app runs (TV 2026-12-24). It is then seen here for the first time as the TV's own, kept, and raised again. */
static struct { char path[96], was[32]; int no; } gov[16];
static int gov_n;
static void cpu_find(void)
{
	glob_t g;
	if (glob(ROOTD_CPU, GLOB_BRACE, NULL, &g))
		return;
	for (size_t i = 0; i < g.gl_pathc && gov_n < 16; i++)
		if (strlen(g.gl_pathv[i]) < sizeof(gov[0].path))
			strcpy(gov[gov_n++].path, g.gl_pathv[i]);
	globfree(&g);
}
static void cpu_fast(void)
{
	char was[32];
	for (int i = 0; i < gov_n; i++) {
		if (gov[i].no || rw(gov[i].path, was, sizeof(was), NULL) || !strcmp(was, "performance"))
			continue;
		if (rw(gov[i].path, NULL, 0, "performance"))
			gov[i].no = 1; /* it has no such governor (GPU of an OLED83C6: only simple_ondemand) */
		else
			strcpy(gov[i].was, was);
	}
}

/* the TV's screen state, line by line, from a luna-send that ends with this process (its stdin closes) */
static int power_open(void)
{
	int in; /* stays open */
	return luna(0, "luna://com.webos.service.tvpower/power/getPowerState", "{\"subscribe\":true}", &in);
}

/* false: luna-send has ended */
static int power_read(int fd, const char *dark)
{
	static char buf[1024];
	static size_t n;
	ssize_t k = read(fd, buf + n, sizeof(buf) - 1 - n);
	if (k <= 0) {
		unlink(dark);
		return 0;
	}
	buf[n += (size_t)k] = 0;
	for (char *e; (e = strchr(buf, '\n')); memmove(buf, e + 1, n + 1)) {
		char state[32], *s = strstr(buf, "\"state\"");
		*e = 0, n -= (size_t)(e + 1 - buf);
		if (!s || s > e || sscanf(s + 7, " : \"%31[^\"]", state) != 1)
			continue;
		if (!strcmp(state, "Screen Saver") || !strcmp(state, "Screen Off"))
			close(open(dark, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0644));
		else
			unlink(dark);
	}
	if (n == sizeof(buf) - 1)
		n = 0;
	return 1;
}

int rootd_main(int argc, char **argv)
{
	struct sockaddr_un a = {.sun_family = AF_UNIX};
	if (argc != 6 || geteuid() != 0 || strlen(argv[2]) >= sizeof(a.sun_path))
		return 2; /* no root: Homebrew Channel is there, but not elevated */
	uid_t uid = (uid_t)strtoul(argv[3], NULL, 10);
	pid_t pid = (pid_t)atoi(argv[4]);
	app = pid;
	usb_on = !strcmp(argv[5], "1");
	char proc[32], dark[sizeof(a.sun_path) + 8];
	struct stat st;
	snprintf(proc, sizeof(proc), "/proc/%d", (int)pid);
	if (pid <= 1 || stat(proc, &st) || st.st_uid != uid)
		return 2;
	strcpy(a.sun_path, argv[2]);
	snprintf(dark, sizeof(dark), "%s.dark", a.sun_path);
	for (int i = 3; i < 1024; i++)
		close(i); /* Homebrew Channel's own sockets and files, inherited */
	struct sigaction sa = {.sa_handler = on_stop};
	sigaction(SIGTERM, &sa, NULL), sigaction(SIGINT, &sa, NULL), sigaction(SIGHUP, &sa, NULL);
	int s = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
	if (s < 0)
		return 1;
	setpriority(PRIO_PROCESS, (id_t)pid, -5); /* before the socket is there: the launcher waits for it, its children inherit */
	cpu_find(), cpu_fast();
	unlink(a.sun_path), unlink(dark);
	umask(0); /* who asks is checked in serve() */
	setsid(); /* not stopped with Homebrew Channel's service */
	struct stat mine = {0};
	int rc = bind(s, (struct sockaddr *)&a, sizeof(a)) || listen(s, 8);
	lstat(a.sun_path, &mine);
	signal(SIGCHLD, SIG_IGN);
	int power = rc ? -1 : power_open();
	while (!rc && !stop && !stat(proc, &st) && st.st_uid == uid) {
		struct pollfd p[2] = {{s, POLLIN, 0}, {power, POLLIN, 0}}; /* -1 is skipped */
		int c = poll(p, 2, 1000) > 0 && p[0].revents ? accept4(s, NULL, NULL, SOCK_CLOEXEC) : -1;
		if (p[1].revents && !power_read(power, dark))
			close(power), power = -1;
		if (c >= 0)
			serve(c, uid), close(c);
		cpu_fast();
	}
	for (int i = 0; i < gov_n; i++)
		if (gov[i].was[0])
			rw(gov[i].path, NULL, 0, gov[i].was);
	if (!lstat(a.sun_path, &st) && st.st_ino == mine.st_ino) /* or the app was opened again and this is the new helper's */
		unlink(a.sun_path), unlink(dark);
	return rc;
}
