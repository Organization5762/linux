// SPDX-License-Identifier: GPL-2.0
/*
 * rp1_pio_mailbox_ping - Measure RP1 PIO mailbox ioctl round-trip latency
 *
 * Build:
 *   cc -O2 -Wall -Wextra -o rp1_pio_mailbox_ping rp1_pio_mailbox_ping.c
 *
 * Usage:
 *   ./rp1_pio_mailbox_ping [fifo|claimed] [iterations] [/dev/pioX]
 *
 * Notes:
 *   - "fifo" issues PIO_IOC_SM_FIFO_STATE ioctls (response path).
 *   - "claimed" issues PIO_IOC_SM_IS_CLAIMED ioctls (request path).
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

struct rp1_pio_sm_claim_args {
	uint16_t mask;
};

struct rp1_pio_sm_fifo_state_args {
	uint16_t sm;
	uint8_t tx;
	uint8_t rsvd;
	uint16_t level;
	uint8_t empty;
	uint8_t full;
};

#define PIO_IOC_MAGIC 102
#define PIO_IOC_SM_IS_CLAIMED \
	_IOW(PIO_IOC_MAGIC, 22, struct rp1_pio_sm_claim_args)
#define PIO_IOC_SM_FIFO_STATE \
	_IOW(PIO_IOC_MAGIC, 44, struct rp1_pio_sm_fifo_state_args)

static uint64_t nsec_now(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC_RAW, &ts);
	return (uint64_t)ts.tv_sec * 1000000000ull + ts.tv_nsec;
}

static int bench_fifo(int fd, unsigned long iters, unsigned long *err_count)
{
	struct rp1_pio_sm_fifo_state_args args = {
		.sm = 0,
		.tx = 1,
	};
	unsigned long i;

	for (i = 0; i < 1000; i++)
		(void)ioctl(fd, PIO_IOC_SM_FIFO_STATE, &args);

	for (i = 0; i < iters; i++) {
		if (ioctl(fd, PIO_IOC_SM_FIFO_STATE, &args) < 0)
			(*err_count)++;
	}

	return 0;
}

static int bench_claimed(int fd, unsigned long iters, unsigned long *err_count)
{
	struct rp1_pio_sm_claim_args args = {
		.mask = 1,
	};
	unsigned long i;

	for (i = 0; i < 1000; i++)
		(void)ioctl(fd, PIO_IOC_SM_IS_CLAIMED, &args);

	for (i = 0; i < iters; i++) {
		if (ioctl(fd, PIO_IOC_SM_IS_CLAIMED, &args) < 0)
			(*err_count)++;
	}

	return 0;
}

int main(int argc, char **argv)
{
	const char *mode = (argc > 1) ? argv[1] : "fifo";
	unsigned long iters = (argc > 2) ? strtoul(argv[2], NULL, 10) : 200000;
	const char *dev_path = (argc > 3) ? argv[3] : "/dev/pio0";
	unsigned long err_count = 0;
	uint64_t t0;
	uint64_t t1;
	double sec;
	double calls_per_sec;
	double usec_per_call;
	int fd;
	int ret;

	fd = open(dev_path, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		fprintf(stderr, "open %s failed: %s\n", dev_path, strerror(errno));
		return 1;
	}

	t0 = nsec_now();
	if (strcmp(mode, "fifo") == 0)
		ret = bench_fifo(fd, iters, &err_count);
	else if (strcmp(mode, "claimed") == 0)
		ret = bench_claimed(fd, iters, &err_count);
	else
		ret = -EINVAL;
	t1 = nsec_now();

	close(fd);

	if (ret < 0) {
		fprintf(stderr, "invalid mode: %s (expected fifo|claimed)\n", mode);
		return 2;
	}

	sec = (double)(t1 - t0) / 1e9;
	calls_per_sec = (double)iters / sec;
	usec_per_call = (sec * 1e6) / (double)iters;

	printf("{\"mode\":\"%s\",\"iters\":%lu,\"errors\":%lu,\"seconds\":%.6f,"
	       "\"calls_per_sec\":%.2f,\"usec_per_call\":%.3f}\n",
	       mode, iters, err_count, sec, calls_per_sec, usec_per_call);
	printf("%s: %lu calls in %.3f ms -> %.2f calls/s (%.3f us/call), errors=%lu\n",
	       mode, iters, sec * 1000.0, calls_per_sec, usec_per_call, err_count);

	return err_count ? 3 : 0;
}
