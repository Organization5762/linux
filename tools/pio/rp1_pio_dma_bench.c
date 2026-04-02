// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * RP1 PIO DMA throughput benchmark
 *
 * Build on a Raspberry Pi 5 with libpio installed:
 *   gcc -O2 -Wall -Wextra -I/usr/include/piolib -o rp1_pio_dma_bench \
 *       tools/pio/rp1_pio_dma_bench.c -lpio -lm
 *
 * Example:
 *   ./rp1_pio_dma_bench 200000000 32 65532 3 1
 *   ./rp1_pio_dma_bench 200000000 32 65532 3 1 4194304 0x80000110
 *
 * This mirrors the simple benchmark from raspberrypi/utils#116:
 * one PIO instruction consumes FIFO data every cycle while the host
 * repeatedly feeds the SM using the rp1-pio DMA path.
 */

#include <errno.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include <piolib/piolib.h>

#define BENCH_WRAP_TARGET 0
#define BENCH_WRAP 0
#define DEFAULT_FREQUENCY_HZ 200000000.0
#define DEFAULT_OUT_COUNT 32
#define DEFAULT_XFER_SIZE 65532U
#define DEFAULT_DURATION_SEC 3.0
#define DEFAULT_BUF_COUNT 1U
#define DATABUF_WORDS (1U << 20)

static uint32_t databuf[DATABUF_WORDS];

static uint16_t bench_program_instructions[] = {
	0x6020, /* out x, 32 */
};

static const pio_program_t bench_program = {
	.instructions = bench_program_instructions,
	.length = 1,
	.origin = -1,
	.pio_version = 0,
};

static double monotonic_seconds(void)
{
	struct timespec ts;

	if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
		perror("clock_gettime");
		exit(1);
	}

	return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

static void usage(const char *argv0)
{
	fprintf(stderr,
		"Usage: %s [frequency_hz] [out_count] [xfer_size] [duration_sec] [buf_count] [data_bytes] [dmactrl]\n"
		"Defaults: frequency=%g out_count=%d xfer_size=%u duration=%g buf_count=%u data_bytes=%zu dmactrl=kernel-default\n",
		argv0, DEFAULT_FREQUENCY_HZ, DEFAULT_OUT_COUNT,
		DEFAULT_XFER_SIZE, DEFAULT_DURATION_SEC, DEFAULT_BUF_COUNT,
		sizeof(databuf));
}

static float bench_program_init(PIO pio, uint sm, uint offset, double freq_hz)
{
	pio_sm_config c = pio_get_default_sm_config();
	float div;
	int div_int;
	int div_frac;

	sm_config_set_wrap(&c, offset + BENCH_WRAP_TARGET, offset + BENCH_WRAP);
	sm_config_set_out_shift(&c, false, true, 32);
	sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);

	div = (float)clock_get_hz(clk_sys) / (float)freq_hz;
	if (div < 1.0f)
		div = 1.0f;
	if (div > 65535.0f)
		div = 65535.0f;

	div_int = (int)div;
	div_frac = (int)((div - (float)div_int) * 256.0f);

	sm_config_set_clkdiv_int_frac(&c, (uint16_t)div_int, (uint8_t)div_frac);
	pio_sm_init(pio, sm, offset, &c);
	pio_sm_set_enabled(pio, sm, true);

	return (float)clock_get_hz(clk_sys) /
	       ((float)div_int + ((float)div_frac / 256.0f));
}

int main(int argc, char **argv)
{
	double requested_frequency = DEFAULT_FREQUENCY_HZ;
	int out_count = DEFAULT_OUT_COUNT;
	unsigned int xfer_size = DEFAULT_XFER_SIZE;
	double duration_sec = DEFAULT_DURATION_SEC;
	unsigned int buf_count = DEFAULT_BUF_COUNT;
	size_t data_bytes = sizeof(databuf);
	uint32_t dmactrl = 0;
	PIO pio;
	uint offset;
	uint sm;
	float actual_frequency;
	double t0;
	double t1;
	double dt;
	size_t total_xfer = 0;
	double rate_bps;
	int sm_i = -1;
	int ret;
	int exit_code = 1;
	bool program_loaded = false;

	if (argc > 1) {
		requested_frequency = atof(argv[1]);
		if (requested_frequency <= 0) {
			usage(argv[0]);
			return 2;
		}
	}
	if (argc > 2) {
		out_count = atoi(argv[2]);
		if (out_count < 1 || out_count > 32) {
			usage(argv[0]);
			return 2;
		}
	}
	if (argc > 3) {
		xfer_size = (unsigned int)strtoul(argv[3], NULL, 0);
		if (xfer_size == 0) {
			usage(argv[0]);
			return 2;
		}
	}
	if (argc > 4) {
		duration_sec = atof(argv[4]);
		if (duration_sec <= 0) {
			usage(argv[0]);
			return 2;
		}
	}
	if (argc > 5) {
		buf_count = (unsigned int)strtoul(argv[5], NULL, 0);
		if (buf_count == 0) {
			usage(argv[0]);
			return 2;
		}
	}
	if (argc > 6) {
		data_bytes = (size_t)strtoull(argv[6], NULL, 0);
		if (data_bytes == 0 || data_bytes > sizeof(databuf) ||
		    (data_bytes & 3) != 0) {
			usage(argv[0]);
			return 2;
		}
	}
	if (argc > 7) {
		dmactrl = (uint32_t)strtoul(argv[7], NULL, 0);
		if (dmactrl == 0) {
			usage(argv[0]);
			return 2;
		}
	}

	pio = pio0;
	if (PIO_IS_ERR(pio)) {
		fprintf(stderr, "Failed to open pio0: %d\n", PIO_ERR_VAL(pio));
		goto out;
	}

	sm_i = pio_claim_unused_sm(pio, true);
	if (sm_i < 0) {
		fprintf(stderr, "Failed to claim a state machine: %d\n", sm_i);
		goto out;
	}
	sm = (uint)sm_i;

	ret = pio_sm_config_xfer(pio, sm, PIO_DIR_TO_SM, xfer_size, buf_count);
	if (ret < 0) {
		fprintf(stderr, "pio_sm_config_xfer failed: %d (%s)\n",
			ret, strerror(-ret));
		goto out;
	}
	if (dmactrl)
		pio_sm_set_dmactrl(pio, sm, true, dmactrl);

	bench_program_instructions[0] = (uint16_t)pio_encode_out(pio_x, (uint)out_count);
	offset = pio_add_program(pio, &bench_program);
	if (pio_get_error(pio)) {
		fprintf(stderr, "pio_add_program failed\n");
		goto out;
	}
	program_loaded = true;

	actual_frequency = bench_program_init(pio, sm, offset, requested_frequency);
	pio_sm_clear_fifos(pio, sm);

	t0 = monotonic_seconds();
	do {
		ret = pio_sm_xfer_data(pio, sm, PIO_DIR_TO_SM,
				       data_bytes, databuf);
		if (ret < 0) {
			fprintf(stderr, "pio_sm_xfer_data failed: %d (%s)\n",
				ret, strerror(-ret));
			goto out;
		}
		total_xfer += data_bytes;
		t1 = monotonic_seconds();
	} while ((t1 - t0) < duration_sec);

	dt = t1 - t0;
	rate_bps = (double)total_xfer / dt;

	fprintf(stderr,
		"requested_frequency=%.3fMHz actual_frequency=%.3fMHz out_count=%d xfer_size=%u buf_count=%u data_bytes=%zu dmactrl=%s0x%08x\n",
		requested_frequency / 1e6, actual_frequency / 1e6, out_count, xfer_size, buf_count,
		data_bytes, dmactrl ? "" : "kernel-default ", dmactrl);
	fprintf(stderr,
		"%zu bytes in %.1fms -> %.2f MiB/s (%.2f MB/s)\n",
		total_xfer, dt * 1e3, rate_bps / 1048576.0, rate_bps / 1e6);
	printf("{\"requested_frequency\":%.0f,\"actual_frequency\":%.0f,"
	       "\"out_count\":%d,\"xfer_size\":%u,\"buf_count\":%u,\"data_bytes\":%zu,\"dmactrl\":%u,\"seconds\":%.3f,"
	       "\"bytes\":%zu,\"rate_Bps\":%.3f,\"rate_MiBps\":%.3f,\"rate_MBps\":%.3f}\n",
	       requested_frequency, actual_frequency, out_count, xfer_size, buf_count, data_bytes,
	       dmactrl, dt, total_xfer, rate_bps, rate_bps / 1048576.0, rate_bps / 1e6);

	exit_code = 0;

out:
	if (!PIO_IS_ERR(pio)) {
		if (program_loaded) {
			(void)pio_sm_set_enabled(pio, sm, false);
			(void)pio_sm_clear_fifos(pio, sm);
			(void)pio_remove_program(pio, &bench_program, offset);
		}
		if (sm_i >= 0)
			(void)pio_sm_unclaim(pio, (uint)sm_i);
		pio_close(pio);
	}

	return exit_code;
}
