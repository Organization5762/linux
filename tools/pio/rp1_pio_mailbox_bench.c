// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * RP1 PIO mailbox round-trip benchmark
 *
 * Measures firmware-backed PIO ioctl latency and throughput by repeatedly
 * issuing PIO_IOC_SM_IS_CLAIMED, which exercises the RP1 firmware mailbox
 * path with minimal side effects.
 *
 * Build on a Raspberry Pi 5:
 *   gcc -O2 -Wall -Wextra -o rp1_pio_mailbox_bench \
 *       tools/pio/rp1_pio_mailbox_bench.c
 *
 * Example:
 *   ./rp1_pio_mailbox_bench 40000 2000 /dev/pio0
 */

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

#include "../../include/uapi/misc/rp1_pio_if.h"

#define DEFAULT_ITERS 40000U
#define DEFAULT_WARMUP 2000U
#define DEFAULT_DEVNODE "/dev/pio0"

static uint64_t monotonic_raw_ns(void)
{
	struct timespec ts;

	if (clock_gettime(CLOCK_MONOTONIC_RAW, &ts) != 0) {
		perror("clock_gettime(CLOCK_MONOTONIC_RAW)");
		exit(1);
	}

	return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static int cmp_u64(const void *a, const void *b)
{
	const uint64_t ua = *(const uint64_t *)a;
	const uint64_t ub = *(const uint64_t *)b;

	if (ua < ub)
		return -1;
	if (ua > ub)
		return 1;
	return 0;
}

static uint64_t percentile(const uint64_t *sorted, size_t n, double p)
{
	size_t idx;

	if (!n)
		return 0;
	if (p <= 0.0)
		return sorted[0];
	if (p >= 100.0)
		return sorted[n - 1];

	idx = (size_t)((p / 100.0) * (double)(n - 1));
	return sorted[idx];
}

static void usage(const char *argv0)
{
	fprintf(stderr, "Usage: %s [iterations] [warmup] [device]\n", argv0);
	fprintf(stderr, "Defaults: iterations=%u warmup=%u device=%s\n",
		DEFAULT_ITERS, DEFAULT_WARMUP, DEFAULT_DEVNODE);
}

int main(int argc, char **argv)
{
	const char *devnode = DEFAULT_DEVNODE;
	unsigned int iters = DEFAULT_ITERS;
	unsigned int warmup = DEFAULT_WARMUP;
	struct rp1_pio_sm_claim_args args = { .mask = 1 };
	uint64_t *samples = NULL;
	uint64_t t_start, t_end;
	uint64_t min_ns, max_ns;
	long double sum_ns = 0.0L;
	long double avg_ns;
	long double total_ns;
	double calls_per_sec;
	double mib_per_sec_equiv;
	int fd = -1;
	unsigned int i;

	if (argc > 1) {
		iters = (unsigned int)strtoul(argv[1], NULL, 0);
		if (!iters) {
			usage(argv[0]);
			return 2;
		}
	}
	if (argc > 2) {
		warmup = (unsigned int)strtoul(argv[2], NULL, 0);
	}
	if (argc > 3)
		devnode = argv[3];
	if (argc > 4) {
		usage(argv[0]);
		return 2;
	}

	fd = open(devnode, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		fprintf(stderr, "open(%s) failed: %s\n", devnode, strerror(errno));
		return 1;
	}

	samples = calloc(iters, sizeof(*samples));
	if (!samples) {
		perror("calloc");
		close(fd);
		return 1;
	}

	for (i = 0; i < warmup; i++) {
		int ret = ioctl(fd, PIO_IOC_SM_IS_CLAIMED, &args);
		if (ret < 0) {
			fprintf(stderr, "warmup ioctl failed at %u: %s\n",
				i, strerror(errno));
			free(samples);
			close(fd);
			return 1;
		}
	}

	t_start = monotonic_raw_ns();
	for (i = 0; i < iters; i++) {
		uint64_t call_start = monotonic_raw_ns();
		int ret = ioctl(fd, PIO_IOC_SM_IS_CLAIMED, &args);
		uint64_t call_end = monotonic_raw_ns();

		if (ret < 0) {
			fprintf(stderr, "ioctl failed at %u: %s\n", i, strerror(errno));
			free(samples);
			close(fd);
			return 1;
		}

		samples[i] = call_end - call_start;
	}
	t_end = monotonic_raw_ns();

	close(fd);

	min_ns = samples[0];
	max_ns = samples[0];
	for (i = 0; i < iters; i++) {
		uint64_t v = samples[i];

		sum_ns += (long double)v;
		if (v < min_ns)
			min_ns = v;
		if (v > max_ns)
			max_ns = v;
	}

	qsort(samples, iters, sizeof(*samples), cmp_u64);

	avg_ns = sum_ns / (long double)iters;
	total_ns = (long double)(t_end - t_start);
	calls_per_sec = ((double)iters * 1e9) / (double)(t_end - t_start);
	/* Equivalent bytes/s if each call moved a 4-byte control word */
	mib_per_sec_equiv = (calls_per_sec * 4.0) / 1048576.0;

	fprintf(stderr,
		"dev=%s warmup=%u iterations=%u\n",
		devnode, warmup, iters);
	fprintf(stderr,
		"latency(ns): min=%" PRIu64 " p50=%" PRIu64 " p95=%" PRIu64
		" p99=%" PRIu64 " max=%" PRIu64 " avg=%.1Lf\n",
		min_ns,
		percentile(samples, iters, 50.0),
		percentile(samples, iters, 95.0),
		percentile(samples, iters, 99.0),
		max_ns, avg_ns);
	fprintf(stderr,
		"throughput: %.2f calls/s (%.2f MiB/s equivalent control-path rate)\n",
		calls_per_sec, mib_per_sec_equiv);

	printf("{\"dev\":\"%s\",\"warmup\":%u,\"iterations\":%u,"
	       "\"total_ns\":%.0Lf,\"calls_per_sec\":%.3f,"
	       "\"lat_min_ns\":%" PRIu64 ",\"lat_p50_ns\":%" PRIu64 ","
	       "\"lat_p95_ns\":%" PRIu64 ",\"lat_p99_ns\":%" PRIu64 ","
	       "\"lat_max_ns\":%" PRIu64 ",\"lat_avg_ns\":%.3Lf}\n",
	       devnode, warmup, iters,
	       total_ns, calls_per_sec,
	       min_ns, percentile(samples, iters, 50.0),
	       percentile(samples, iters, 95.0),
	       percentile(samples, iters, 99.0),
	       max_ns, avg_ns);

	free(samples);
	return 0;
}
