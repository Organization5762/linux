// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * RP1 PIO DMA mode sweep benchmark
 *
 * Runs several DMA->PIO TX benchmark modes inside a single process so one PIO
 * client and one state machine are reused across the whole sweep. This avoids
 * cross-process state-machine leaks while still re-running DMA configuration
 * for each mode after changing the rp1_pio module parameters via sysfs.
 *
 * Run this as root (or with sudo).
 *
 * Example:
 *   sudo ./rp1_pio_dma_sweep 200000000 32 65532 1 1 4194304 3
 */

#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include <piolib/piolib.h>

#define BENCH_WRAP_TARGET 0
#define BENCH_WRAP 0
#define DEFAULT_FREQUENCY_HZ 200000000.0
#define DEFAULT_OUT_COUNT 32
#define DEFAULT_XFER_SIZE 65532U
#define DEFAULT_DURATION_SEC 1.0
#define DEFAULT_BUF_COUNT 1U
#define DEFAULT_DATA_BYTES (1U << 22)
#define DEFAULT_SAMPLES 3U
#define DEFAULT_USERPAGES_MIN_BYTES (256U * 1024U)
#define PARAM_DIR "/sys/module/rp1_pio/parameters"
#define DATABUF_WORDS (1U << 20)

struct bench_mode {
	const char *name;
	int tx_align_128b;
	int tx_use_cyclic;
	int tx_use_sram;
	int tx_use_user_pages;
	int tx_cache_user_pages;
	int tx_user_pages_min_bytes;
	int tx_min_buf_count;
	bool uses_align;
	bool uses_cyclic;
	bool uses_sram;
	bool uses_user_pages;
	bool uses_cache_user_pages;
	bool uses_user_pages_min_bytes;
	bool uses_min_buf_count;
};

struct mode_run {
	struct bench_mode mode;
	double *rates_mib;
	unsigned int sample_count;
	double actual_frequency;
	double median_mib;
	double mean_mib;
	double min_mib;
	double max_mib;
	int error_code;
};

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

static int path_exists(const char *path)
{
	struct stat st;

	return stat(path, &st) == 0;
}

static int write_param_int(const char *name, int value)
{
	char path[256];
	FILE *fp;

	snprintf(path, sizeof(path), "%s/%s", PARAM_DIR, name);
	if (!path_exists(path))
		return 0;

	fp = fopen(path, "w");
	if (!fp)
		return -errno;

	if (fprintf(fp, "%d\n", value) < 0) {
		int err = errno ? -errno : -EIO;

		fclose(fp);
		return err;
	}

	if (fclose(fp) != 0)
		return errno ? -errno : -EIO;

	return 0;
}

static int apply_mode(const struct bench_mode *mode)
{
	int ret;

	if (mode->uses_align) {
		ret = write_param_int("tx_align_128b", mode->tx_align_128b);
		if (ret)
			return ret;
	}
	if (mode->uses_cyclic) {
		ret = write_param_int("tx_use_cyclic", mode->tx_use_cyclic);
		if (ret)
			return ret;
	}
	if (mode->uses_sram) {
		ret = write_param_int("tx_use_sram", mode->tx_use_sram);
		if (ret)
			return ret;
	}
	if (mode->uses_user_pages) {
		ret = write_param_int("tx_use_user_pages", mode->tx_use_user_pages);
		if (ret)
			return ret;
	}
	if (mode->uses_cache_user_pages) {
		ret = write_param_int("tx_cache_user_pages",
				      mode->tx_cache_user_pages);
		if (ret)
			return ret;
	}
	if (mode->uses_user_pages_min_bytes) {
		ret = write_param_int("tx_user_pages_min_bytes",
				      mode->tx_user_pages_min_bytes);
		if (ret)
			return ret;
	}
	if (mode->uses_min_buf_count) {
		ret = write_param_int("tx_min_buf_count", mode->tx_min_buf_count);
		if (ret)
			return ret;
	}

	return 0;
}

static int cmp_double(const void *a, const void *b)
{
	double da = *(const double *)a;
	double db = *(const double *)b;

	if (da < db)
		return -1;
	if (da > db)
		return 1;
	return 0;
}

static void summarize_run(struct mode_run *run)
{
	double sum = 0.0;
	double *sorted;
	unsigned int i;

	if (!run->sample_count)
		return;

	run->min_mib = run->rates_mib[0];
	run->max_mib = run->rates_mib[0];
	for (i = 0; i < run->sample_count; i++) {
		double v = run->rates_mib[i];

		sum += v;
		if (v < run->min_mib)
			run->min_mib = v;
		if (v > run->max_mib)
			run->max_mib = v;
	}
	run->mean_mib = sum / (double)run->sample_count;

	sorted = malloc(sizeof(*sorted) * run->sample_count);
	if (!sorted) {
		perror("malloc");
		exit(1);
	}

	memcpy(sorted, run->rates_mib, sizeof(*sorted) * run->sample_count);
	qsort(sorted, run->sample_count, sizeof(*sorted), cmp_double);
	if (run->sample_count & 1) {
		run->median_mib = sorted[run->sample_count / 2];
	} else {
		unsigned int mid = run->sample_count / 2;

		run->median_mib = (sorted[mid - 1] + sorted[mid]) / 2.0;
	}

	free(sorted);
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

static int run_sample(PIO pio, uint sm, uint offset, double frequency_hz,
		      unsigned int out_count, unsigned int xfer_size,
		      double duration_sec, unsigned int buf_count,
		      size_t data_bytes, struct mode_run *run)
{
	double t0;
	double t1;
	double dt;
	size_t total_xfer = 0;
	float actual_frequency;
	int ret;

	pio_sm_set_enabled(pio, sm, false);
	pio_sm_clear_fifos(pio, sm);

	ret = pio_sm_config_xfer(pio, sm, PIO_DIR_TO_SM, xfer_size, buf_count);
	if (ret < 0)
		return ret;

	bench_program_instructions[0] = (uint16_t)pio_encode_out(pio_x, out_count);
	actual_frequency = bench_program_init(pio, sm, offset, frequency_hz);
	pio_sm_clear_fifos(pio, sm);

	t0 = monotonic_seconds();
	do {
		ret = pio_sm_xfer_data(pio, sm, PIO_DIR_TO_SM, data_bytes, databuf);
		if (ret < 0)
			return ret;
		total_xfer += data_bytes;
		t1 = monotonic_seconds();
	} while ((t1 - t0) < duration_sec);

	pio_sm_set_enabled(pio, sm, false);

	dt = t1 - t0;
	run->actual_frequency = actual_frequency;
	run->rates_mib[run->sample_count++] =
		((double)total_xfer / dt) / 1048576.0;

	return 0;
}

static void usage(const char *argv0)
{
	fprintf(stderr,
		"Usage: %s [frequency_hz] [out_count] [xfer_size] [duration_sec] [buf_count] [data_bytes] [samples]\n",
		argv0);
}

int main(int argc, char **argv)
{
	double frequency_hz = DEFAULT_FREQUENCY_HZ;
	unsigned int out_count = DEFAULT_OUT_COUNT;
	unsigned int xfer_size = DEFAULT_XFER_SIZE;
	double duration_sec = DEFAULT_DURATION_SEC;
	unsigned int buf_count = DEFAULT_BUF_COUNT;
	size_t data_bytes = DEFAULT_DATA_BYTES;
	unsigned int samples = DEFAULT_SAMPLES;
	struct bench_mode modes[7];
	struct mode_run runs[7];
	unsigned int mode_count = 0;
	PIO pio = NULL;
	uint offset = 0;
	uint sm = 0;
	int sm_i = -1;
	unsigned int i;
	unsigned int j;
	double baseline = 0.0;
	bool program_loaded = false;
	int exit_code = 1;

	if (argc > 1)
		frequency_hz = atof(argv[1]);
	if (argc > 2)
		out_count = (unsigned int)strtoul(argv[2], NULL, 0);
	if (argc > 3)
		xfer_size = (unsigned int)strtoul(argv[3], NULL, 0);
	if (argc > 4)
		duration_sec = atof(argv[4]);
	if (argc > 5)
		buf_count = (unsigned int)strtoul(argv[5], NULL, 0);
	if (argc > 6)
		data_bytes = (size_t)strtoull(argv[6], NULL, 0);
	if (argc > 7)
		samples = (unsigned int)strtoul(argv[7], NULL, 0);
	if (frequency_hz <= 0 || !out_count || out_count > 32 || !xfer_size ||
	    duration_sec <= 0 || !buf_count || !samples || !data_bytes ||
	    data_bytes > sizeof(databuf) || (data_bytes & 3)) {
		usage(argv[0]);
		return 2;
	}

	modes[mode_count++] = (struct bench_mode){
		.name = "baseline",
		.tx_align_128b = 0,
		.tx_use_cyclic = 0,
		.tx_use_sram = 0,
		.tx_use_user_pages = 0,
		.tx_cache_user_pages = 0,
		.tx_user_pages_min_bytes = DEFAULT_USERPAGES_MIN_BYTES,
		.tx_min_buf_count = 1,
		.uses_align = path_exists(PARAM_DIR "/tx_align_128b"),
		.uses_cyclic = path_exists(PARAM_DIR "/tx_use_cyclic"),
		.uses_sram = path_exists(PARAM_DIR "/tx_use_sram"),
		.uses_user_pages = path_exists(PARAM_DIR "/tx_use_user_pages"),
		.uses_cache_user_pages = path_exists(PARAM_DIR "/tx_cache_user_pages"),
		.uses_user_pages_min_bytes = path_exists(PARAM_DIR "/tx_user_pages_min_bytes"),
		.uses_min_buf_count = path_exists(PARAM_DIR "/tx_min_buf_count"),
	};
	if (modes[0].uses_min_buf_count) {
		modes[mode_count++] = (struct bench_mode){
			.name = "buffered",
			.tx_align_128b = 0,
			.tx_use_cyclic = 0,
			.tx_use_sram = 0,
			.tx_use_user_pages = 0,
			.tx_cache_user_pages = 0,
			.tx_user_pages_min_bytes = DEFAULT_USERPAGES_MIN_BYTES,
			.tx_min_buf_count = 4,
			.uses_align = modes[0].uses_align,
			.uses_cyclic = modes[0].uses_cyclic,
			.uses_sram = modes[0].uses_sram,
			.uses_user_pages = modes[0].uses_user_pages,
			.uses_cache_user_pages = modes[0].uses_cache_user_pages,
			.uses_user_pages_min_bytes = modes[0].uses_user_pages_min_bytes,
			.uses_min_buf_count = true,
		};
	}
	if (modes[0].uses_align) {
		modes[mode_count++] = (struct bench_mode){
			.name = "aligned",
			.tx_align_128b = 1,
			.tx_use_cyclic = 0,
			.tx_use_sram = 0,
			.tx_use_user_pages = 0,
			.tx_cache_user_pages = 0,
			.tx_user_pages_min_bytes = DEFAULT_USERPAGES_MIN_BYTES,
			.tx_min_buf_count = modes[0].uses_min_buf_count ? 4 : 0,
			.uses_align = true,
			.uses_cyclic = modes[0].uses_cyclic,
			.uses_sram = modes[0].uses_sram,
			.uses_user_pages = modes[0].uses_user_pages,
			.uses_cache_user_pages = modes[0].uses_cache_user_pages,
			.uses_user_pages_min_bytes = modes[0].uses_user_pages_min_bytes,
			.uses_min_buf_count = modes[0].uses_min_buf_count,
		};
	}
	if (modes[0].uses_align && modes[0].uses_sram) {
		modes[mode_count++] = (struct bench_mode){
			.name = "sram",
			.tx_align_128b = 1,
			.tx_use_cyclic = 0,
			.tx_use_sram = 1,
			.tx_use_user_pages = 0,
			.tx_cache_user_pages = 0,
			.tx_user_pages_min_bytes = DEFAULT_USERPAGES_MIN_BYTES,
			.tx_min_buf_count = modes[0].uses_min_buf_count ? 4 : 0,
			.uses_align = true,
			.uses_cyclic = modes[0].uses_cyclic,
			.uses_sram = true,
			.uses_user_pages = modes[0].uses_user_pages,
			.uses_cache_user_pages = modes[0].uses_cache_user_pages,
			.uses_user_pages_min_bytes = modes[0].uses_user_pages_min_bytes,
			.uses_min_buf_count = modes[0].uses_min_buf_count,
		};
	}
	if (modes[0].uses_align && modes[0].uses_cyclic) {
		modes[mode_count++] = (struct bench_mode){
			.name = "cyclic",
			.tx_align_128b = 1,
			.tx_use_cyclic = 1,
			.tx_use_sram = 0,
			.tx_use_user_pages = 0,
			.tx_cache_user_pages = 0,
			.tx_user_pages_min_bytes = DEFAULT_USERPAGES_MIN_BYTES,
			.tx_min_buf_count = modes[0].uses_min_buf_count ? 4 : 0,
			.uses_align = true,
			.uses_cyclic = true,
			.uses_sram = modes[0].uses_sram,
			.uses_user_pages = modes[0].uses_user_pages,
			.uses_cache_user_pages = modes[0].uses_cache_user_pages,
			.uses_user_pages_min_bytes = modes[0].uses_user_pages_min_bytes,
			.uses_min_buf_count = modes[0].uses_min_buf_count,
		};
	}
	if (modes[0].uses_align && modes[0].uses_user_pages) {
		modes[mode_count++] = (struct bench_mode){
			.name = "userpages",
			.tx_align_128b = 1,
			.tx_use_cyclic = 0,
			.tx_use_sram = 0,
			.tx_use_user_pages = 1,
			.tx_cache_user_pages = modes[0].uses_cache_user_pages ? 1 : 0,
			.tx_user_pages_min_bytes = DEFAULT_USERPAGES_MIN_BYTES,
			.tx_min_buf_count = modes[0].uses_min_buf_count ? 4 : 0,
			.uses_align = true,
			.uses_cyclic = modes[0].uses_cyclic,
			.uses_sram = modes[0].uses_sram,
			.uses_user_pages = true,
			.uses_cache_user_pages = modes[0].uses_cache_user_pages,
			.uses_user_pages_min_bytes = modes[0].uses_user_pages_min_bytes,
			.uses_min_buf_count = modes[0].uses_min_buf_count,
		};
	}
	if (modes[0].uses_align && modes[0].uses_user_pages &&
	    modes[0].uses_cache_user_pages) {
		modes[mode_count++] = (struct bench_mode){
			.name = "userpages_nocache",
			.tx_align_128b = 1,
			.tx_use_cyclic = 0,
			.tx_use_sram = 0,
			.tx_use_user_pages = 1,
			.tx_cache_user_pages = 0,
			.tx_user_pages_min_bytes = DEFAULT_USERPAGES_MIN_BYTES,
			.tx_min_buf_count = modes[0].uses_min_buf_count ? 4 : 0,
			.uses_align = true,
			.uses_cyclic = modes[0].uses_cyclic,
			.uses_sram = modes[0].uses_sram,
			.uses_user_pages = true,
			.uses_cache_user_pages = true,
			.uses_user_pages_min_bytes = modes[0].uses_user_pages_min_bytes,
			.uses_min_buf_count = modes[0].uses_min_buf_count,
		};
	}

	memset(runs, 0, sizeof(runs));
	for (i = 0; i < mode_count; i++) {
		runs[i].mode = modes[i];
		runs[i].rates_mib = calloc(samples, sizeof(*runs[i].rates_mib));
		if (!runs[i].rates_mib) {
			perror("calloc");
			goto out;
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

	offset = pio_add_program(pio, &bench_program);
	if (pio_get_error(pio)) {
		fprintf(stderr, "pio_add_program failed\n");
		goto out;
	}
	program_loaded = true;

	for (i = 0; i < mode_count; i++) {
		int ret = apply_mode(&runs[i].mode);

		if (ret < 0) {
			runs[i].error_code = ret;
			continue;
		}

		for (j = 0; j < samples; j++) {
			ret = run_sample(pio, sm, offset, frequency_hz, out_count,
					 xfer_size, duration_sec, buf_count,
					 data_bytes, &runs[i]);
			if (ret < 0) {
				runs[i].error_code = ret;
				break;
			}
		}
		if (runs[i].sample_count)
			summarize_run(&runs[i]);
		if (!strcmp(runs[i].mode.name, "baseline") && runs[i].sample_count)
			baseline = runs[i].median_mib;
	}

	printf("mode      median MiB/s  mean MiB/s  delta vs baseline\n");
	printf("--------  ------------  ----------  -----------------\n");
	for (i = 0; i < mode_count; i++) {
		if (runs[i].error_code) {
			printf("%-8s  error         error       %s\n",
			       runs[i].mode.name, strerror(-runs[i].error_code));
			continue;
		}
		if (!strcmp(runs[i].mode.name, "baseline")) {
			printf("%-8s  %12.2f  %10.2f  n/a\n",
			       runs[i].mode.name, runs[i].median_mib,
			       runs[i].mean_mib);
		} else {
			double delta = ((runs[i].median_mib - baseline) / baseline) * 100.0;

			printf("%-8s  %12.2f  %10.2f  %+0.1f%%\n",
			       runs[i].mode.name, runs[i].median_mib,
			       runs[i].mean_mib, delta);
		}
	}

	for (i = 0; i < mode_count; i++) {
		if (runs[i].error_code) {
			printf("{\"mode\":\"%s\",\"out_count\":%u,\"xfer_size\":%u,"
			       "\"buf_count\":%u,\"data_bytes\":%zu,\"samples\":%u,"
			       "\"error_code\":%d,\"error\":\"%s\",\"tx_align_128b\":%d,"
			       "\"tx_use_cyclic\":%d,\"tx_use_sram\":%d,"
			       "\"tx_use_user_pages\":%d,\"tx_cache_user_pages\":%d,"
			       "\"tx_user_pages_min_bytes\":%d,\"tx_min_buf_count\":%d}\n",
			       runs[i].mode.name, out_count, xfer_size, buf_count, data_bytes,
			       samples, runs[i].error_code, strerror(-runs[i].error_code),
			       runs[i].mode.uses_align ? runs[i].mode.tx_align_128b : -1,
			       runs[i].mode.uses_cyclic ? runs[i].mode.tx_use_cyclic : -1,
			       runs[i].mode.uses_sram ? runs[i].mode.tx_use_sram : -1,
			       runs[i].mode.uses_user_pages ? runs[i].mode.tx_use_user_pages : -1,
			       runs[i].mode.uses_cache_user_pages ?
				       runs[i].mode.tx_cache_user_pages : -1,
			       runs[i].mode.uses_user_pages_min_bytes ?
				       runs[i].mode.tx_user_pages_min_bytes : -1,
			       runs[i].mode.uses_min_buf_count ? runs[i].mode.tx_min_buf_count : -1);
			continue;
		}
		printf("{\"mode\":\"%s\",\"out_count\":%u,\"xfer_size\":%u,"
		       "\"buf_count\":%u,\"data_bytes\":%zu,\"samples\":%u,"
		       "\"actual_frequency\":%.0f,\"rate_MiBps_median\":%.3f,"
		       "\"rate_MiBps_mean\":%.3f,\"rate_MiBps_min\":%.3f,"
		       "\"rate_MiBps_max\":%.3f,\"tx_align_128b\":%d,"
		       "\"tx_use_cyclic\":%d,\"tx_use_sram\":%d,"
		       "\"tx_use_user_pages\":%d,\"tx_cache_user_pages\":%d,"
		       "\"tx_user_pages_min_bytes\":%d,\"tx_min_buf_count\":%d}\n",
		       runs[i].mode.name, out_count, xfer_size, buf_count, data_bytes,
		       samples, runs[i].actual_frequency, runs[i].median_mib,
		       runs[i].mean_mib, runs[i].min_mib, runs[i].max_mib,
		       runs[i].mode.uses_align ? runs[i].mode.tx_align_128b : -1,
		       runs[i].mode.uses_cyclic ? runs[i].mode.tx_use_cyclic : -1,
		       runs[i].mode.uses_sram ? runs[i].mode.tx_use_sram : -1,
		       runs[i].mode.uses_user_pages ? runs[i].mode.tx_use_user_pages : -1,
		       runs[i].mode.uses_cache_user_pages ?
			       runs[i].mode.tx_cache_user_pages : -1,
		       runs[i].mode.uses_user_pages_min_bytes ?
			       runs[i].mode.tx_user_pages_min_bytes : -1,
		       runs[i].mode.uses_min_buf_count ? runs[i].mode.tx_min_buf_count : -1);
	}

	exit_code = baseline > 0.0 ? 0 : 1;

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
	for (i = 0; i < mode_count; i++)
		free(runs[i].rates_mib);

	return exit_code;
}
