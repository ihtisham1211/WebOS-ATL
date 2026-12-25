/* condtest.sh: the timed waits of bionic's pthread_cond_t last as long as asked, whatever clock the cond was made with.
 * Built with libpthread.c itself; an app's timespec is bionic's: two longs. */
#include LIBPTHREAD
#include <stdio.h>
#include <time.h>

struct app_ts { long s, ns; };
typedef int wait_fn(bionic_cond_t *, bionic_mutex_t *, const struct timespec *);
static int bad;

static double now(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec / 1e9;
}

static void check(const char *name, wait_fn *f, int absolute, int mono_cond, double wait)
{
	bionic_cond_t c = {0};
	bionic_mutex_t m = {0};
	bionic_condattr_t a = {0};
	bionic_pthread_condattr_init(&a);
	if (mono_cond)
		bionic_pthread_condattr_setclock(&a, CLOCK_MONOTONIC);
	bionic_pthread_cond_init(&c, &a);
	double t0 = now(), at = absolute ? t0 + wait : wait;
	struct app_ts ts = {(long)at, (long)((at - (long)at) * 1e9)};
	bionic_pthread_mutex_lock(&m);
	alarm(5);
	int r = f(&c, &m, (const struct timespec *)&ts);
	double took = now() - t0, want = wait > 0 ? wait : 0;
	int ok = r == ETIMEDOUT && took > want - 0.02 && took < want + 1;
	printf("%s %s, %s cond, %.1f s: returned %d after %.3f s\n", ok ? "PASS" : "FAIL", name, mono_cond ? "monotonic" : "default", wait, r, took);
	fflush(stdout);
	bad |= !ok;
}

int main(void)
{
	for (int mono = 0; mono < 2; mono++) {
		check("monotonic_np", bionic_pthread_cond_timedwait_monotonic_np, 1, mono, 0.3);
		check("monotonic_np", bionic_pthread_cond_timedwait_monotonic_np, 1, mono, -0.5);
		check("monotonic", bionic_pthread_cond_timedwait_monotonic, 1, mono, 0.3);
		check("relative_np", bionic_pthread_cond_timedwait_relative_np, 0, mono, 0.3);
	}
	puts(bad ? "FAIL" : "PASS");
	return bad;
}
