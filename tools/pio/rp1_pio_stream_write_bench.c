// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * RP1 PIO streaming write benchmark
 *
 * Compares:
 *  - scalar TX ioctls
 *  - batched TX vector ioctl
 *  - fd-bound streaming writev path
 *
 * Build:
 *   cc -O2 -Wall -Wextra -o rp1_pio_stream_write_bench rp1_pio_stream_write_bench.c -lm
 *
 * Example:
 *   sudo ./rp1_pio_stream_write_bench
 *   sudo ./rp1_pio_stream_write_bench 32 16 1.0 200000000 32 65532 4
 */

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/ioctl.h>
#include <sys/uio.h>
#include <time.h>
#include <unistd.h>

#include "../../include/uapi/misc/rp1_pio_if.h"

#define DEFAULT_DEV_PATH "/dev/pio0"
#define DEFAULT_FREQUENCY_HZ 200000000.0
#define DEFAULT_OUT_COUNT 32U
#define DEFAULT_XFER_SIZE 65532U
#define DEFAULT_DURATION_SEC 1.0
#define DEFAULT_BUF_COUNT 4U
#define DEFAULT_FRAG_BYTES 32U
#define DEFAULT_FRAGS_PER_CALL 16U
#define CLK_SYS_HZ 200000000.0
#define BENCH_WRAP_TARGET 0U
#define BENCH_WRAP 0U

#define PROC_PIO_SM0_CLKDIV_INT_LSB             16
#define PROC_PIO_SM0_CLKDIV_FRAC_LSB            8
#define PROC_PIO_SM0_EXECCTRL_WRAP_TOP_LSB      12
#define PROC_PIO_SM0_EXECCTRL_WRAP_BOTTOM_LSB   7
#define PROC_PIO_SM0_SHIFTCTRL_IN_SHIFTDIR_LSB  18
#define PROC_PIO_SM0_SHIFTCTRL_AUTOPULL_LSB     17
#define PROC_PIO_SM0_SHIFTCTRL_AUTOPUSH_LSB     16
#define PROC_PIO_SM0_SHIFTCTRL_PUSH_THRESH_LSB  20
#define PROC_PIO_SM0_SHIFTCTRL_OUT_SHIFTDIR_LSB 19
#define PROC_PIO_SM0_SHIFTCTRL_PULL_THRESH_LSB  25
#define PROC_PIO_SM0_SHIFTCTRL_FJOIN_TX_LSB     30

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

static inline void io_write_barrier(void)
{
#if defined(__aarch64__)
	__asm__ __volatile__("dsb oshst" : : : "memory");
#elif defined(__x86_64__) || defined(__i386__)
	__asm__ __volatile__("sfence" : : : "memory");
#else
	__sync_synchronize();
#endif
}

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

static int pio_sm_set_stream(int fd, unsigned int sm, bool enable)
{
	struct rp1_pio_sm_set_stream_args args = {
		.sm = (uint16_t)sm,
		.dir = RP1_PIO_DIR_TO_SM,
		.enable = enable,
	};

	return xioctl(fd, PIO_IOC_SM_SET_STREAM, &args);
}

static int pio_sm_tx_sync(int fd, unsigned int sm)
{
	struct rp1_pio_sm_tx_sync_args args = {
		.sm = (uint16_t)sm,
		.flags = RP1_PIO_TX_SYNC_WAIT_DMA | RP1_PIO_TX_SYNC_DRAIN_FIFO,
	};

	return xioctl(fd, PIO_IOC_SM_TX_SYNC, &args);
}

static int pio_sm_get_stream_info(int fd, unsigned int sm,
				  struct rp1_pio_sm_stream_info_args *args)
{
	memset(args, 0, sizeof(*args));
	args->sm = (uint16_t)sm;
	return xioctl(fd, PIO_IOC_SM_GET_STREAM_INFO, args);
}

static int pio_sm_get_fifo_map_info(int fd, unsigned int sm, unsigned int dir,
				    struct rp1_pio_sm_fifo_map_info_args *args)
{
	memset(args, 0, sizeof(*args));
	args->sm = (uint16_t)sm;
	args->dir = (uint16_t)dir;
	return xioctl(fd, PIO_IOC_SM_GET_FIFO_MAP_INFO, args);
}

static int pio_sm_stream_commit(int fd, unsigned int sm, unsigned int data_bytes)
{
	struct rp1_pio_sm_stream_commit_args args = {
		.sm = (uint16_t)sm,
		.data_bytes = data_bytes,
	};

	return xioctl(fd, PIO_IOC_SM_STREAM_COMMIT, &args);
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
				      unsigned int frag_stride,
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
			args.data = buf + ((size_t)i * frag_stride);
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
				     unsigned int frag_stride,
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
		vecs[i].data = (uintptr_t)(buf + ((size_t)i * frag_stride));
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

static struct bench_result run_stream_writev(int fd, unsigned int sm,
					     unsigned int frag_bytes,
					     unsigned int frag_stride,
					     unsigned int frags_per_call,
					     double duration_sec,
					     uint8_t *buf,
					     struct iovec *iov)
{
	size_t call_bytes = (size_t)frag_bytes * frags_per_call;
	uint64_t start;
	uint64_t stop;
	struct bench_result result = { .mode = "writev" };
	unsigned int i;

	for (i = 0; i < frags_per_call; i++) {
		iov[i].iov_base = buf + ((size_t)i * frag_stride);
		iov[i].iov_len = frag_bytes;
	}

	if (pio_sm_tx_sync(fd, sm) < 0) {
		perror("PIO_IOC_SM_TX_SYNC");
		exit(1);
	}
	if (pio_sm_set_stream(fd, sm, true) < 0) {
		perror("PIO_IOC_SM_SET_STREAM enable");
		exit(1);
	}

	start = nsec_now();
	stop = start + (uint64_t)(duration_sec * 1e9);

	do {
		ssize_t written = writev(fd, iov, (int)frags_per_call);

		if (written < 0) {
			perror("writev");
			exit(1);
		}
		if ((size_t)written != call_bytes) {
			fprintf(stderr, "short writev: %zd of %zu bytes\n",
				written, call_bytes);
			exit(1);
		}

		result.total_bytes += call_bytes;
		result.total_frags += frags_per_call;
		result.total_syscalls++;
	} while (nsec_now() < stop);

	if (fsync(fd) != 0) {
		perror("fsync");
		exit(1);
	}

	result.seconds = (double)(nsec_now() - start) / 1e9;
	result.rate_bps = (double)result.total_bytes / result.seconds;
	result.rate_mib = result.rate_bps / 1048576.0;
	result.rate_mb = result.rate_bps / 1e6;
	result.frag_rate = (double)result.total_frags / result.seconds;
	result.syscall_rate = (double)result.total_syscalls / result.seconds;

	if (pio_sm_set_stream(fd, sm, false) < 0) {
		perror("PIO_IOC_SM_SET_STREAM disable");
		exit(1);
	}

	return result;
}

static struct bench_result run_stream_mmap(int fd, unsigned int sm,
					   unsigned int frag_bytes,
					   unsigned int frags_per_call,
					   double duration_sec,
					   uint8_t *buf)
{
	struct rp1_pio_sm_stream_info_args info;
	struct bench_result result = { .mode = "mmap" };
	size_t call_bytes = (size_t)frag_bytes * frags_per_call;
	uint8_t *ring;
	unsigned int slot = 0;
	uint64_t start;
	uint64_t stop;
	int ret;

	ret = pio_sm_tx_sync(fd, sm);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_TX_SYNC");
		exit(1);
	}
	ret = pio_sm_set_stream(fd, sm, true);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_SET_STREAM enable");
		exit(1);
	}
	ret = pio_sm_get_stream_info(fd, sm, &info);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_GET_STREAM_INFO");
		exit(1);
	}
	if (call_bytes > info.slot_bytes) {
		fprintf(stderr, "mmap bench call_bytes=%zu exceeds slot_bytes=%u\n",
			call_bytes, info.slot_bytes);
		exit(1);
	}

	ring = mmap(NULL, info.mmap_bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	if (ring == MAP_FAILED) {
		perror("mmap");
		exit(1);
	}

	start = nsec_now();
	stop = start + (uint64_t)(duration_sec * 1e9);

	do {
		uint8_t *dst = ring + ((size_t)slot * info.slot_stride);

		memcpy(dst, buf, call_bytes);
		ret = pio_sm_stream_commit(fd, sm, (unsigned int)call_bytes);
		if (ret < 0) {
			errno = -ret;
			perror("PIO_IOC_SM_STREAM_COMMIT");
			exit(1);
		}

		slot = (slot + 1) % info.slot_count;
		result.total_bytes += call_bytes;
		result.total_frags += frags_per_call;
		result.total_syscalls++;
	} while (nsec_now() < stop);

	if (fsync(fd) != 0) {
		perror("fsync");
		exit(1);
	}

	result.seconds = (double)(nsec_now() - start) / 1e9;
	result.rate_bps = (double)result.total_bytes / result.seconds;
	result.rate_mib = result.rate_bps / 1048576.0;
	result.rate_mb = result.rate_bps / 1e6;
	result.frag_rate = (double)result.total_frags / result.seconds;
	result.syscall_rate = (double)result.total_syscalls / result.seconds;

	if (munmap(ring, info.mmap_bytes) != 0) {
		perror("munmap");
		exit(1);
	}
	if (pio_sm_set_stream(fd, sm, false) < 0) {
		perror("PIO_IOC_SM_SET_STREAM disable");
		exit(1);
	}

	return result;
}

static struct bench_result run_fifo_map(int fd, unsigned int sm,
					unsigned int frag_bytes,
					unsigned int frags_per_call,
					double duration_sec,
					uint8_t *buf,
					bool writecombine)
{
	struct rp1_pio_sm_fifo_map_info_args info;
	struct bench_result result = { .mode = writecombine ? "fifo_wc" : "fifo" };
	size_t call_bytes = (size_t)frag_bytes * frags_per_call;
	size_t word_count = call_bytes / sizeof(uint32_t);
	volatile uint32_t *fifo;
	const uint32_t *words = (const uint32_t *)buf;
	uint8_t *map;
	off_t map_off;
	uint64_t start;
	uint64_t stop;
	size_t i;
	int ret;

	ret = pio_sm_tx_sync(fd, sm);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_TX_SYNC");
		exit(1);
	}

	ret = pio_sm_get_fifo_map_info(fd, sm, RP1_PIO_DIR_TO_SM, &info);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_GET_FIFO_MAP_INFO");
		exit(1);
	}
	if (call_bytes & 3 || info.mmap_bytes < 4096 ||
	    info.fifo_offset + sizeof(*fifo) > info.mmap_bytes) {
		fprintf(stderr, "invalid fifo map info\n");
		exit(1);
	}

	map_off = writecombine ? (off_t)info.mmap_wc_offset : (off_t)info.mmap_offset;

	map = mmap(NULL, info.mmap_bytes, PROT_READ | PROT_WRITE, MAP_SHARED,
		   fd, map_off);
	if (map == MAP_FAILED) {
		perror(writecombine ? "mmap fifo_wc" : "mmap fifo");
		exit(1);
	}

	fifo = (volatile uint32_t *)(map + info.fifo_offset);
	start = nsec_now();
	stop = start + (uint64_t)(duration_sec * 1e9);

	do {
		for (i = 0; i < word_count; i++)
			*fifo = words[i];
		if (writecombine)
			io_write_barrier();

		result.total_bytes += call_bytes;
		result.total_frags += frags_per_call;
	} while (nsec_now() < stop);

	ret = pio_sm_tx_sync(fd, sm);
	if (ret < 0) {
		errno = -ret;
		perror("PIO_IOC_SM_TX_SYNC");
		exit(1);
	}

	if (munmap(map, info.mmap_bytes) != 0) {
		perror("munmap fifo");
		exit(1);
	}

	result.seconds = (double)(nsec_now() - start) / 1e9;
	result.rate_bps = (double)result.total_bytes / result.seconds;
	result.rate_mib = result.rate_bps / 1048576.0;
	result.rate_mb = result.rate_bps / 1e6;
	result.frag_rate = (double)result.total_frags / result.seconds;
	result.syscall_rate = 0.0;

	return result;
}

static void print_result(const struct bench_result *result)
{
	fprintf(stderr,
		"%-6s: %.2f MiB/s (%.2f MB/s), %.0f frags/s, %.0f syscalls/s\n",
		result->mode, result->rate_mib, result->rate_mb,
		result->frag_rate, result->syscall_rate);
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
	unsigned int frag_stride = DEFAULT_FRAG_BYTES;
	unsigned int frags_per_call = DEFAULT_FRAGS_PER_CALL;
	double duration_sec = DEFAULT_DURATION_SEC;
	double requested_frequency = DEFAULT_FREQUENCY_HZ;
	unsigned int out_count = DEFAULT_OUT_COUNT;
	unsigned int xfer_size = DEFAULT_XFER_SIZE;
	unsigned int buf_count = DEFAULT_BUF_COUNT;
	const char *dev_path = DEFAULT_DEV_PATH;
	const char *frag_stride_env;
	struct rp1_pio_xfer_vec32 *vecs = NULL;
	struct iovec *iov = NULL;
	uint8_t *buf = NULL;
	uint8_t *linear_buf = NULL;
	double actual_frequency;
	struct bench_result scalar;
	struct bench_result batch;
	struct bench_result writev_result;
	struct bench_result mmap_result;
	struct bench_result fifo_result;
	struct bench_result fifo_wc_result;
	bool run_mmap = false;
	bool run_fifo_mmio = false;
	bool run_fifo_wc = false;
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
	frag_stride_env = getenv("RP1_PIO_FRAG_STRIDE");
	if (frag_stride_env && *frag_stride_env)
		frag_stride = (unsigned int)strtoul(frag_stride_env, NULL, 0);
	if (getenv("RP1_PIO_RUN_MMAP"))
		run_mmap = true;
	if (getenv("RP1_PIO_RUN_FIFO_MAP"))
		run_fifo_mmio = true;
	if (getenv("RP1_PIO_RUN_FIFO_MAP_WC"))
		run_fifo_wc = true;

	if (!frag_bytes || !frags_per_call || frag_bytes > xfer_size ||
	    (frag_bytes & 3) || frag_stride < frag_bytes || (frag_stride & 3) ||
	    duration_sec <= 0.0 || requested_frequency <= 0.0 ||
	    !out_count || out_count > 32 || !xfer_size || !buf_count) {
		usage(argv[0]);
		return 2;
	}

	fd = open(dev_path, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		perror("open");
		return 1;
	}

	buf = malloc((size_t)frag_stride * frags_per_call);
	if (!buf) {
		perror("malloc");
		goto out;
	}

	linear_buf = malloc((size_t)frag_bytes * frags_per_call);
	if (!linear_buf) {
		perror("malloc");
		goto out;
	}

	vecs = calloc(frags_per_call, sizeof(*vecs));
	if (!vecs) {
		perror("calloc");
		goto out;
	}

	iov = calloc(frags_per_call, sizeof(*iov));
	if (!iov) {
		perror("calloc");
		goto out;
	}

	for (i = 0; i < frags_per_call; i++) {
		unsigned int j;
		uint8_t *frag = buf + ((size_t)i * frag_stride);
		uint8_t *linear = linear_buf + ((size_t)i * frag_bytes);

		for (j = 0; j < frag_bytes; j++) {
			uint8_t value = (uint8_t)(((size_t)i * frag_bytes + j) * 17u + 3u);

			frag[j] = value;
			linear[j] = value;
		}
	}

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

	scalar = run_scalar(fd, sm, frag_bytes, frag_stride,
			    frags_per_call, duration_sec, buf);
	batch = run_batch(fd, sm, frag_bytes, frag_stride,
			  frags_per_call, duration_sec, buf, vecs);
	writev_result = run_stream_writev(fd, sm, frag_bytes, frag_stride,
					  frags_per_call,
					  duration_sec, buf, iov);
	memset(&mmap_result, 0, sizeof(mmap_result));
	mmap_result.mode = "mmap";
	if (run_mmap)
		mmap_result = run_stream_mmap(fd, sm, frag_bytes, frags_per_call,
					      duration_sec, linear_buf);
	memset(&fifo_result, 0, sizeof(fifo_result));
	fifo_result.mode = "fifo";
	if (run_fifo_mmio)
		fifo_result = run_fifo_map(fd, sm, frag_bytes, frags_per_call,
					   duration_sec, linear_buf, false);
	memset(&fifo_wc_result, 0, sizeof(fifo_wc_result));
	fifo_wc_result.mode = "fifo_wc";
	if (run_fifo_wc)
		fifo_wc_result = run_fifo_map(fd, sm, frag_bytes, frags_per_call,
					      duration_sec, linear_buf, true);

	fprintf(stderr,
		"frag_bytes=%u frag_stride=%u frags_per_call=%u duration=%.3fs requested_frequency=%.3fMHz actual_frequency=%.3fMHz xfer_size=%u buf_count=%u\n",
		frag_bytes, frag_stride, frags_per_call, duration_sec,
		requested_frequency / 1e6, actual_frequency / 1e6,
		xfer_size, buf_count);
	print_result(&scalar);
	print_result(&batch);
	print_result(&writev_result);
	if (run_mmap)
		print_result(&mmap_result);
	if (run_fifo_mmio)
		print_result(&fifo_result);
	if (run_fifo_wc)
		print_result(&fifo_wc_result);
	printf("{\"frag_bytes\":%u,\"frag_stride\":%u,\"frags_per_call\":%u,\"duration\":%.3f,"
	       "\"requested_frequency\":%.0f,\"actual_frequency\":%.0f,"
	       "\"xfer_size\":%u,\"buf_count\":%u,"
	       "\"scalar_MiBps\":%.3f,\"batch_MiBps\":%.3f,\"writev_MiBps\":%.3f,\"mmap_MiBps\":%.3f,\"fifo_MiBps\":%.3f,\"fifo_wc_MiBps\":%.3f,"
	       "\"scalar_syscalls_ps\":%.3f,\"batch_syscalls_ps\":%.3f,\"writev_syscalls_ps\":%.3f,\"mmap_syscalls_ps\":%.3f,\"fifo_syscalls_ps\":%.3f,\"fifo_wc_syscalls_ps\":%.3f}\n",
	       frag_bytes, frag_stride, frags_per_call, duration_sec,
	       requested_frequency, actual_frequency, xfer_size, buf_count,
	       scalar.rate_mib, batch.rate_mib, writev_result.rate_mib, mmap_result.rate_mib,
	       fifo_result.rate_mib, fifo_wc_result.rate_mib,
	       scalar.syscall_rate, batch.syscall_rate, writev_result.syscall_rate,
	       mmap_result.syscall_rate, fifo_result.syscall_rate,
	       fifo_wc_result.syscall_rate);

	exit_code = 0;

out:
	if (fd >= 0) {
		if (offset >= 0) {
			(void)pio_sm_set_enabled_raw(fd, sm, false);
			(void)pio_sm_clear_fifos_raw(fd, sm);
			(void)pio_remove_program(fd, (unsigned int)offset);
		}
		if (sm < RP1_PIO_SM_COUNT)
			(void)pio_sm_unclaim(fd, sm);
		close(fd);
	}

	free(iov);
	free(vecs);
	free(linear_buf);
	free(buf);
	return exit_code;
}
