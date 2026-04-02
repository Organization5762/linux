// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * RP1 PIO small-transfer batch benchmark
 *
 * Compares the existing scalar TX ioctl path against the batched vector path
 * for many small fragments headed to one state machine.
 *
 * Build:
 *   cc -O2 -Wall -Wextra -o rp1_pio_xfer_batch_bench rp1_pio_xfer_batch_bench.c -lm
 *
 * Example:
 *   sudo ./rp1_pio_xfer_batch_bench
 *   sudo ./rp1_pio_xfer_batch_bench 32 16 1.0 200000000 32 65532 1
 */

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

#include "../../include/uapi/misc/rp1_pio_if.h"

#define DEFAULT_DEV_PATH "/dev/pio0"
#define DEFAULT_FREQUENCY_HZ 200000000.0
#define DEFAULT_OUT_COUNT 32U
#define DEFAULT_XFER_SIZE 65532U
#define DEFAULT_DURATION_SEC 1.0
#define DEFAULT_BUF_COUNT 1U
#define DEFAULT_FRAG_BYTES 32U
#define DEFAULT_FRAGS_PER_CALL 16U
#define CLK_SYS_HZ 200000000.0
#define BENCH_WRAP_TARGET 0U
#define BENCH_WRAP 0U

#define PROC_PIO_SM0_CLKDIV_INT_LSB            16
#define PROC_PIO_SM0_CLKDIV_FRAC_LSB           8
#define PROC_PIO_SM0_EXECCTRL_WRAP_TOP_LSB     12
#define PROC_PIO_SM0_EXECCTRL_WRAP_BOTTOM_LSB  7
#define PROC_PIO_SM0_SHIFTCTRL_IN_SHIFTDIR_LSB 18
#define PROC_PIO_SM0_SHIFTCTRL_AUTOPULL_LSB    17
#define PROC_PIO_SM0_SHIFTCTRL_AUTOPUSH_LSB    16
#define PROC_PIO_SM0_SHIFTCTRL_PUSH_THRESH_LSB 20
#define PROC_PIO_SM0_SHIFTCTRL_OUT_SHIFTDIR_LSB 19
#define PROC_PIO_SM0_SHIFTCTRL_PULL_THRESH_LSB 25
#define PROC_PIO_SM0_SHIFTCTRL_FJOIN_TX_LSB    30

#define PIO_INSTR_BITS_OUT 0x6000u

enum pio_fifo_join {
	PIO_FIFO_JOIN_NONE = 0,
	PIO_FIFO_JOIN_TX = 1,
	PIO_FIFO_JOIN_RX = 2,
};

enum pio_src_dest {
	pio_x = 1u,
};

struct bench_result {
	const char *mode;
	double seconds;
	size_t total_bytes;
	uint64_t total_frags;
	uint64_t total_syscalls;
	double rate_bps;
	double rate_mib;
	double rate_mb;
	double frag_rate;
	double syscall_rate;
};

static uint64_t nsec_now(void)
{
	struct timespec ts;

	if (clock_gettime(CLOCK_MONOTONIC_RAW, &ts) != 0) {
		perror("clock_gettime");
		exit(1);
	}

	return (uint64_t)ts.tv_sec * 1000000000ull + ts.tv_nsec;
}

static uint32_t pio_encode_out(enum pio_src_dest dest, unsigned int count)
{
	return PIO_INSTR_BITS_OUT | ((dest & 7u) << 5u) | (count & 0x1fu);
}

static void sm_config_set_clkdiv_int_frac(rp1_pio_sm_config *c,
					  uint16_t div_int, uint8_t div_frac)
{
	c->clkdiv = ((uint32_t)div_frac << PROC_PIO_SM0_CLKDIV_FRAC_LSB) |
		    ((uint32_t)div_int << PROC_PIO_SM0_CLKDIV_INT_LSB);
}

static void sm_config_set_wrap(rp1_pio_sm_config *c, unsigned int wrap_target,
			       unsigned int wrap)
{
	c->execctrl &= ~(((uint32_t)0x1fu << PROC_PIO_SM0_EXECCTRL_WRAP_TOP_LSB) |
			 ((uint32_t)0x1fu << PROC_PIO_SM0_EXECCTRL_WRAP_BOTTOM_LSB));
	c->execctrl |= ((uint32_t)wrap_target << PROC_PIO_SM0_EXECCTRL_WRAP_BOTTOM_LSB) |
		       ((uint32_t)wrap << PROC_PIO_SM0_EXECCTRL_WRAP_TOP_LSB);
}

static void sm_config_set_in_shift(rp1_pio_sm_config *c, bool shift_right,
				   bool autopush, unsigned int push_threshold)
{
	c->shiftctrl &= ~(((uint32_t)1u << PROC_PIO_SM0_SHIFTCTRL_IN_SHIFTDIR_LSB) |
			  ((uint32_t)1u << PROC_PIO_SM0_SHIFTCTRL_AUTOPUSH_LSB) |
			  ((uint32_t)0x1fu << PROC_PIO_SM0_SHIFTCTRL_PUSH_THRESH_LSB));
	c->shiftctrl |= ((uint32_t)shift_right << PROC_PIO_SM0_SHIFTCTRL_IN_SHIFTDIR_LSB) |
			((uint32_t)autopush << PROC_PIO_SM0_SHIFTCTRL_AUTOPUSH_LSB) |
			((uint32_t)(push_threshold & 0x1fu) << PROC_PIO_SM0_SHIFTCTRL_PUSH_THRESH_LSB);
}

static void sm_config_set_out_shift(rp1_pio_sm_config *c, bool shift_right,
				    bool autopull, unsigned int pull_threshold)
{
	c->shiftctrl &= ~(((uint32_t)1u << PROC_PIO_SM0_SHIFTCTRL_OUT_SHIFTDIR_LSB) |
			  ((uint32_t)1u << PROC_PIO_SM0_SHIFTCTRL_AUTOPULL_LSB) |
			  ((uint32_t)0x1fu << PROC_PIO_SM0_SHIFTCTRL_PULL_THRESH_LSB));
	c->shiftctrl |= ((uint32_t)shift_right << PROC_PIO_SM0_SHIFTCTRL_OUT_SHIFTDIR_LSB) |
			((uint32_t)autopull << PROC_PIO_SM0_SHIFTCTRL_AUTOPULL_LSB) |
			((uint32_t)(pull_threshold & 0x1fu) << PROC_PIO_SM0_SHIFTCTRL_PULL_THRESH_LSB);
}

static void sm_config_set_fifo_join(rp1_pio_sm_config *c, enum pio_fifo_join join)
{
	c->shiftctrl &= ~(((uint32_t)1u << PROC_PIO_SM0_SHIFTCTRL_FJOIN_TX_LSB) |
			  ((uint32_t)1u << (PROC_PIO_SM0_SHIFTCTRL_FJOIN_TX_LSB + 1)));
	c->shiftctrl |= (uint32_t)join << PROC_PIO_SM0_SHIFTCTRL_FJOIN_TX_LSB;
}

static rp1_pio_sm_config pio_get_default_sm_config(void)
{
	rp1_pio_sm_config c = { 0 };

	sm_config_set_clkdiv_int_frac(&c, 1, 0);
	sm_config_set_wrap(&c, 0, 31);
	sm_config_set_in_shift(&c, true, false, 32);
	sm_config_set_out_shift(&c, true, false, 32);

	return c;
}

static int xioctl(int fd, unsigned long req, void *arg)
{
	int ret = ioctl(fd, req, arg);

	if (ret < 0)
		return -errno;
	return ret;
}

static int pio_claim_unused_sm(int fd)
{
	struct rp1_pio_sm_claim_args args = { .mask = 0 };

	return xioctl(fd, PIO_IOC_SM_CLAIM, &args);
}

static int pio_sm_unclaim(int fd, unsigned int sm)
{
	struct rp1_pio_sm_claim_args args = { .mask = (uint16_t)(1u << sm) };

	return xioctl(fd, PIO_IOC_SM_UNCLAIM, &args);
}

static int pio_sm_config_xfer32(int fd, unsigned int sm, unsigned int dir,
				unsigned int buf_size, unsigned int buf_count)
{
	struct rp1_pio_sm_config_xfer32_args args = {
		.sm = (uint16_t)sm,
		.dir = (uint16_t)dir,
		.buf_size = buf_size,
		.buf_count = buf_count,
	};

	return xioctl(fd, PIO_IOC_SM_CONFIG_XFER32, &args);
}

static int pio_add_program(int fd, unsigned int out_count)
{
	struct rp1_pio_add_program_args args = {
		.num_instrs = 1,
		.origin = RP1_PIO_ORIGIN_ANY,
	};

	args.instrs[0] = (uint16_t)pio_encode_out(pio_x, out_count);
	return xioctl(fd, PIO_IOC_ADD_PROGRAM, &args);
}

static int pio_remove_program(int fd, unsigned int offset)
{
	struct rp1_pio_remove_program_args args = {
		.num_instrs = 1,
		.origin = (uint16_t)offset,
	};

	return xioctl(fd, PIO_IOC_REMOVE_PROGRAM, &args);
}

static int pio_sm_init_raw(int fd, unsigned int sm, unsigned int initial_pc,
			   const rp1_pio_sm_config *config)
{
	struct rp1_pio_sm_init_args args = {
		.sm = (uint16_t)sm,
		.initial_pc = (uint16_t)initial_pc,
		.config = *config,
	};

	return xioctl(fd, PIO_IOC_SM_INIT, &args);
}

static int pio_sm_clear_fifos_raw(int fd, unsigned int sm)
{
	struct rp1_pio_sm_clear_fifos_args args = { .sm = (uint16_t)sm };

	return xioctl(fd, PIO_IOC_SM_CLEAR_FIFOS, &args);
}

static int pio_sm_set_enabled_raw(int fd, unsigned int sm, bool enabled)
{
	struct rp1_pio_sm_set_enabled_args args = {
		.mask = (uint16_t)(1u << sm),
		.enable = enabled,
	};

	return xioctl(fd, PIO_IOC_SM_SET_ENABLED, &args);
}

static double bench_program_init(int fd, unsigned int sm, unsigned int offset,
				 double freq_hz)
{
	rp1_pio_sm_config c = pio_get_default_sm_config();
	double div = CLK_SYS_HZ / freq_hz;
	int div_int;
	int div_frac;
	int ret;

	sm_config_set_wrap(&c, offset + BENCH_WRAP_TARGET, offset + BENCH_WRAP);
	sm_config_set_out_shift(&c, false, true, 32);
	sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);

	if (div < 1.0)
		div = 1.0;
	if (div > 65535.0)
		div = 65535.0;

	div_int = (int)div;
	div_frac = (int)((div - (double)div_int) * 256.0);
	sm_config_set_clkdiv_int_frac(&c, (uint16_t)div_int, (uint8_t)div_frac);

	ret = pio_sm_init_raw(fd, sm, offset, &c);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_INIT");
		exit(1);
	}

	ret = pio_sm_set_enabled_raw(fd, sm, true);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_SET_ENABLED");
		exit(1);
	}

	return CLK_SYS_HZ / ((double)div_int + ((double)div_frac / 256.0));
}

static struct bench_result run_scalar(int fd, unsigned int sm, unsigned int frag_bytes,
				      unsigned int frags_per_call, double duration_sec,
				      uint8_t *buf)
{
	struct rp1_pio_sm_xfer_data32_args args = {
		.sm = (uint16_t)sm,
		.dir = RP1_PIO_DIR_TO_SM,
		.data_bytes = frag_bytes,
	};
	uint64_t start = nsec_now();
	uint64_t stop = start + (uint64_t)(duration_sec * 1e9);
	struct bench_result result = { .mode = "scalar" };

	do {
		unsigned int i;

		for (i = 0; i < frags_per_call; i++) {
			args.data = buf + ((size_t)i * frag_bytes);
			if (xioctl(fd, PIO_IOC_SM_XFER_DATA32, &args) < 0) {
				perror("PIO_IOC_SM_XFER_DATA32");
				exit(1);
			}
		}

		result.total_bytes += (size_t)frag_bytes * frags_per_call;
		result.total_frags += frags_per_call;
		result.total_syscalls += frags_per_call;
	} while (nsec_now() < stop);

	result.seconds = (double)(nsec_now() - start) / 1e9;
	result.rate_bps = (double)result.total_bytes / result.seconds;
	result.rate_mib = result.rate_bps / 1048576.0;
	result.rate_mb = result.rate_bps / 1e6;
	result.frag_rate = (double)result.total_frags / result.seconds;
	result.syscall_rate = (double)result.total_syscalls / result.seconds;

	return result;
}

static struct bench_result run_batch(int fd, unsigned int sm, unsigned int frag_bytes,
				     unsigned int frags_per_call, double duration_sec,
				     uint8_t *buf,
				     struct rp1_pio_xfer_vec32 *vecs)
{
	struct rp1_pio_sm_xfer_data32v_args args = {
		.sm = (uint16_t)sm,
		.dir = RP1_PIO_DIR_TO_SM,
		.count = frags_per_call,
		.vectors = (uintptr_t)vecs,
	};
	uint64_t start = nsec_now();
	uint64_t stop = start + (uint64_t)(duration_sec * 1e9);
	struct bench_result result = { .mode = "batch" };
	unsigned int i;

	for (i = 0; i < frags_per_call; i++) {
		vecs[i].data = (uintptr_t)(buf + ((size_t)i * frag_bytes));
		vecs[i].data_bytes = frag_bytes;
		vecs[i].reserved = 0;
	}

	do {
		if (xioctl(fd, PIO_IOC_SM_XFER_DATA32V, &args) < 0) {
			perror("PIO_IOC_SM_XFER_DATA32V");
			exit(1);
		}

		result.total_bytes += (size_t)frag_bytes * frags_per_call;
		result.total_frags += frags_per_call;
		result.total_syscalls++;
	} while (nsec_now() < stop);

	result.seconds = (double)(nsec_now() - start) / 1e9;
	result.rate_bps = (double)result.total_bytes / result.seconds;
	result.rate_mib = result.rate_bps / 1048576.0;
	result.rate_mb = result.rate_bps / 1e6;
	result.frag_rate = (double)result.total_frags / result.seconds;
	result.syscall_rate = (double)result.total_syscalls / result.seconds;

	return result;
}

static void usage(const char *argv0)
{
	fprintf(stderr,
		"Usage: %s [frag_bytes] [frags_per_call] [duration_sec] [frequency_hz] [out_count] [xfer_size] [buf_count] [dev_path]\n"
		"Defaults: frag_bytes=%u frags_per_call=%u duration=%g frequency=%g out_count=%u xfer_size=%u buf_count=%u dev_path=%s\n",
		argv0, DEFAULT_FRAG_BYTES, DEFAULT_FRAGS_PER_CALL, DEFAULT_DURATION_SEC,
		DEFAULT_FREQUENCY_HZ, DEFAULT_OUT_COUNT, DEFAULT_XFER_SIZE,
		DEFAULT_BUF_COUNT, DEFAULT_DEV_PATH);
}

int main(int argc, char **argv)
{
	unsigned int frag_bytes = DEFAULT_FRAG_BYTES;
	unsigned int frags_per_call = DEFAULT_FRAGS_PER_CALL;
	double duration_sec = DEFAULT_DURATION_SEC;
	double requested_frequency = DEFAULT_FREQUENCY_HZ;
	unsigned int out_count = DEFAULT_OUT_COUNT;
	unsigned int xfer_size = DEFAULT_XFER_SIZE;
	unsigned int buf_count = DEFAULT_BUF_COUNT;
	const char *dev_path = DEFAULT_DEV_PATH;
	struct rp1_pio_xfer_vec32 *vecs = NULL;
	uint8_t *buf = NULL;
	double actual_frequency;
	struct bench_result scalar;
	struct bench_result batch;
	unsigned int sm = RP1_PIO_SM_COUNT;
	int fd = -1;
	int offset = -1;
	int ret;
	unsigned int i;
	int exit_code = 1;

	if (argc > 1)
		frag_bytes = (unsigned int)strtoul(argv[1], NULL, 0);
	if (argc > 2)
		frags_per_call = (unsigned int)strtoul(argv[2], NULL, 0);
	if (argc > 3)
		duration_sec = atof(argv[3]);
	if (argc > 4)
		requested_frequency = atof(argv[4]);
	if (argc > 5)
		out_count = (unsigned int)strtoul(argv[5], NULL, 0);
	if (argc > 6)
		xfer_size = (unsigned int)strtoul(argv[6], NULL, 0);
	if (argc > 7)
		buf_count = (unsigned int)strtoul(argv[7], NULL, 0);
	if (argc > 8)
		dev_path = argv[8];

	if (!frag_bytes || !frags_per_call || frag_bytes > xfer_size ||
	    (frag_bytes & 3) || duration_sec <= 0.0 || requested_frequency <= 0.0 ||
	    !out_count || out_count > 32 || !xfer_size || !buf_count) {
		usage(argv[0]);
		return 2;
	}

	fd = open(dev_path, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		perror("open");
		return 1;
	}

	buf = malloc((size_t)frag_bytes * frags_per_call);
	if (!buf) {
		perror("malloc");
		goto out;
	}

	vecs = calloc(frags_per_call, sizeof(*vecs));
	if (!vecs) {
		perror("calloc");
		goto out;
	}

	for (i = 0; i < frag_bytes * frags_per_call; i++)
		buf[i] = (uint8_t)(i * 17u + 3u);

	ret = pio_claim_unused_sm(fd);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_CLAIM");
		goto out;
	}
	sm = (unsigned int)ret;

	ret = pio_sm_config_xfer32(fd, sm, RP1_PIO_DIR_TO_SM, xfer_size, buf_count);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_CONFIG_XFER32");
		goto out;
	}

	offset = pio_add_program(fd, out_count);
	if (offset < 0) {
		errno = -offset;
		perror("PIO_IOC_ADD_PROGRAM");
		goto out;
	}

	actual_frequency = bench_program_init(fd, sm, (unsigned int)offset,
					       requested_frequency);
	ret = pio_sm_clear_fifos_raw(fd, sm);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_CLEAR_FIFOS");
		goto out;
	}

	scalar = run_scalar(fd, sm, frag_bytes, frags_per_call, duration_sec, buf);
	ret = pio_sm_clear_fifos_raw(fd, sm);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_CLEAR_FIFOS");
		goto out;
	}

	batch = run_batch(fd, sm, frag_bytes, frags_per_call, duration_sec, buf, vecs);

	printf("{\"frag_bytes\":%u,\"frags_per_call\":%u,\"duration_sec\":%.3f,"
	       "\"requested_frequency\":%.0f,\"actual_frequency\":%.0f,"
	       "\"out_count\":%u,\"xfer_size\":%u,\"buf_count\":%u,"
	       "\"scalar\":{\"seconds\":%.6f,\"bytes\":%zu,\"frags\":%" PRIu64 ",\"syscalls\":%" PRIu64 ","
	       "\"rate_Bps\":%.3f,\"rate_MiBps\":%.3f,\"rate_MBps\":%.3f,"
	       "\"frag_rate\":%.3f,\"syscall_rate\":%.3f},"
	       "\"batch\":{\"seconds\":%.6f,\"bytes\":%zu,\"frags\":%" PRIu64 ",\"syscalls\":%" PRIu64 ","
	       "\"rate_Bps\":%.3f,\"rate_MiBps\":%.3f,\"rate_MBps\":%.3f,"
	       "\"frag_rate\":%.3f,\"syscall_rate\":%.3f},"
	       "\"speedup_MiBps\":%.3f,\"speedup_frag_rate\":%.3f}\n",
	       frag_bytes, frags_per_call, duration_sec,
	       requested_frequency, actual_frequency, out_count, xfer_size, buf_count,
	       scalar.seconds, scalar.total_bytes, scalar.total_frags, scalar.total_syscalls,
	       scalar.rate_bps, scalar.rate_mib, scalar.rate_mb,
	       scalar.frag_rate, scalar.syscall_rate,
	       batch.seconds, batch.total_bytes, batch.total_frags, batch.total_syscalls,
	       batch.rate_bps, batch.rate_mib, batch.rate_mb,
	       batch.frag_rate, batch.syscall_rate,
	       batch.rate_mib / scalar.rate_mib,
	       batch.frag_rate / scalar.frag_rate);
	fprintf(stderr,
		"frag_bytes=%u frags_per_call=%u requested_frequency=%.3fMHz actual_frequency=%.3fMHz out_count=%u xfer_size=%u buf_count=%u\n",
		frag_bytes, frags_per_call, requested_frequency / 1e6,
		actual_frequency / 1e6, out_count, xfer_size, buf_count);
	fprintf(stderr,
		"scalar: %.2f MiB/s %.0f frags/s %.0f syscalls/s\n",
		scalar.rate_mib, scalar.frag_rate, scalar.syscall_rate);
	fprintf(stderr,
		"batch:  %.2f MiB/s %.0f frags/s %.0f syscalls/s\n",
		batch.rate_mib, batch.frag_rate, batch.syscall_rate);
	fprintf(stderr,
		"speedup: %.2fx MiB/s %.2fx frag-rate\n",
		batch.rate_mib / scalar.rate_mib,
		batch.frag_rate / scalar.frag_rate);
	exit_code = 0;

out:
	if (fd >= 0) {
		if (sm < RP1_PIO_SM_COUNT)
			(void)pio_sm_set_enabled_raw(fd, sm, false);
		if (sm < RP1_PIO_SM_COUNT)
			(void)pio_sm_clear_fifos_raw(fd, sm);
		if (offset >= 0)
			(void)pio_remove_program(fd, (unsigned int)offset);
		if (sm < RP1_PIO_SM_COUNT)
			(void)pio_sm_unclaim(fd, sm);
		close(fd);
	}
	free(vecs);
	free(buf);
	return exit_code;
}
