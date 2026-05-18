/*
 * RP1 HUB75 throughput budget helper.
 *
 * This is a math-only selftest helper for comparing stream formats against
 * measured RP1-side pin-generation ceilings.
 */

#include <errno.h>
#include <getopt.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define DEFAULT_COLS		64
#define DEFAULT_ROWS		64
#define DEFAULT_PWM_BITS	11
#define DEFAULT_PANEL_FPS	300.0
#define DEFAULT_PANELS		4
#define DEFAULT_CLK_MHZ		7.73
#define DEFAULT_STREAM_MIBS	64.0
#define DEFAULT_ROW_US		0.0
#define DEFAULT_ROWCOPY_KHZ	0.0

struct options {
	unsigned int cols;
	unsigned int rows;
	unsigned int pwm_bits;
	unsigned int panels;
	double panel_fps;
	double measured_clk_mhz;
	double measured_stream_mibs;
	double measured_row_us;
	double measured_rowcopy_khz;
};

static double mib_per_sec(uint64_t bytes, double fps)
{
	return ((double)bytes * fps) / (1024.0 * 1024.0);
}

static void usage(const char *argv0)
{
	fprintf(stderr,
		"Usage: %s [options]\n"
		"\n"
		"  --cols N          Matrix columns (default: 64)\n"
		"  --rows N          Matrix rows (default: 64)\n"
		"  --pwm-bits N      PWM bitplanes (default: 11)\n"
		"  --panel-fps F     Target per-panel scan rate (default: 300)\n"
		"  --fps F           Alias for --panel-fps\n"
		"  --panels N        Parallel panel count (default: 4)\n"
		"  --clk-mhz F       Measured shared CLK MHz (default: 7.73)\n"
		"  --row-us F        Measured 64-clock row-plane us including latch\n"
		"  --rowcopy-khz F   Measured 256-byte row-copy krows/s\n"
		"  --stream-mibs F   Measured SRAM stream MiB/s (default: 64)\n"
		"  --help            Show this help\n",
		argv0);
}

static void parse_args(int argc, char **argv, struct options *opts)
{
	static const struct option long_opts[] = {
		{ "cols", required_argument, NULL, 'c' },
		{ "rows", required_argument, NULL, 'r' },
		{ "pwm-bits", required_argument, NULL, 'p' },
		{ "panel-fps", required_argument, NULL, 'f' },
		{ "fps", required_argument, NULL, 'f' },
		{ "panels", required_argument, NULL, 'n' },
		{ "clk-mhz", required_argument, NULL, 'k' },
		{ "row-us", required_argument, NULL, 'u' },
		{ "rowcopy-khz", required_argument, NULL, 'y' },
		{ "stream-mibs", required_argument, NULL, 's' },
		{ "help", no_argument, NULL, 'h' },
		{}
	};
	int c;

	while ((c = getopt_long(argc, argv, "", long_opts, NULL)) != -1) {
		switch (c) {
		case 'c':
			opts->cols = strtoul(optarg, NULL, 0);
			break;
		case 'r':
			opts->rows = strtoul(optarg, NULL, 0);
			break;
		case 'p':
			opts->pwm_bits = strtoul(optarg, NULL, 0);
			break;
		case 'f':
			opts->panel_fps = strtod(optarg, NULL);
			break;
		case 'n':
			opts->panels = strtoul(optarg, NULL, 0);
			break;
		case 'k':
			opts->measured_clk_mhz = strtod(optarg, NULL);
			break;
		case 'u':
			opts->measured_row_us = strtod(optarg, NULL);
			break;
		case 'y':
			opts->measured_rowcopy_khz = strtod(optarg, NULL);
			break;
		case 's':
			opts->measured_stream_mibs = strtod(optarg, NULL);
			break;
		case 'h':
			usage(argv[0]);
			exit(0);
		default:
			usage(argv[0]);
			exit(2);
		}
	}
}

int main(int argc, char **argv)
{
	struct options opts = {
		.cols = DEFAULT_COLS,
		.rows = DEFAULT_ROWS,
		.pwm_bits = DEFAULT_PWM_BITS,
		.panel_fps = DEFAULT_PANEL_FPS,
		.panels = DEFAULT_PANELS,
		.measured_clk_mhz = DEFAULT_CLK_MHZ,
		.measured_stream_mibs = DEFAULT_STREAM_MIBS,
		.measured_row_us = DEFAULT_ROW_US,
		.measured_rowcopy_khz = DEFAULT_ROWCOPY_KHZ,
	};
	uint64_t row_pairs;
	uint64_t clocks_per_frame;
	uint64_t rio_words_per_frame;
	uint64_t rgbmask_words_per_frame;
	uint64_t compact_words_per_frame;
	uint64_t compact_bits_per_row_plane;
	double required_clk_mhz;
	double rio_mibs;
	double rgbmask_mibs;
	double compact_mibs;
	double frame_period_us;
	double shift_us;
	double dwell_budget_us;
	double dwell_per_row_plane_us;
	double measured_frame_fps;
	double row_planes_per_sec;
	double rowcopy_hide_khz;

	parse_args(argc, argv, &opts);

	if (!opts.cols || !opts.rows || !opts.pwm_bits || !opts.panels ||
	    opts.rows % 2 || opts.panel_fps <= 0.0) {
		fprintf(stderr, "invalid geometry\n");
		return 1;
	}

	row_pairs = opts.rows / 2;
	clocks_per_frame = (uint64_t)opts.cols * row_pairs * opts.pwm_bits;
	rio_words_per_frame = row_pairs * opts.pwm_bits *
			      (opts.cols * 2 + 2);
	rgbmask_words_per_frame = row_pairs * opts.pwm_bits * opts.cols;
	compact_bits_per_row_plane = (uint64_t)opts.cols * opts.panels * 6;
	compact_words_per_frame = row_pairs * opts.pwm_bits *
				  ((compact_bits_per_row_plane + 31) / 32);
	required_clk_mhz = (double)clocks_per_frame * opts.panel_fps / 1000000.0;
	rio_mibs = mib_per_sec(rio_words_per_frame * sizeof(uint32_t),
			       opts.panel_fps);
	rgbmask_mibs = mib_per_sec(rgbmask_words_per_frame * sizeof(uint32_t),
				   opts.panel_fps);
	compact_mibs = mib_per_sec(compact_words_per_frame *
				   sizeof(uint32_t), opts.panel_fps);
	frame_period_us = 1000000.0 / opts.panel_fps;
	if (opts.measured_row_us > 0.0)
		shift_us = opts.measured_row_us * row_pairs * opts.pwm_bits;
	else
		shift_us = (double)clocks_per_frame / opts.measured_clk_mhz;
	dwell_budget_us = frame_period_us - shift_us;
	dwell_per_row_plane_us = dwell_budget_us / (row_pairs * opts.pwm_bits);
	measured_frame_fps = 1000000.0 / shift_us;
	row_planes_per_sec = (double)row_pairs * opts.pwm_bits * opts.panel_fps;
	rowcopy_hide_khz = dwell_per_row_plane_us > 0.0 ?
			   1000.0 / dwell_per_row_plane_us : 0.0;

	printf("geometry=%ux%u row_pairs=%llu pwm_bits=%u panels=%u panel_fps=%.3f aggregate_fps=%.3f\n",
	       opts.cols, opts.rows, (unsigned long long)row_pairs,
	       opts.pwm_bits, opts.panels, opts.panel_fps,
	       opts.panel_fps * opts.panels);
	printf("clocks_per_frame=%llu required_clk=%.3fMHz measured_clk=%.3fMHz clk_margin=%.3fx\n",
	       (unsigned long long)clocks_per_frame, required_clk_mhz,
	       opts.measured_clk_mhz,
	       opts.measured_clk_mhz / required_clk_mhz);
	printf("rio32_words_per_frame=%llu rio32_stream=%.3fMiB/s\n",
	       (unsigned long long)rio_words_per_frame, rio_mibs);
	printf("rgbmask32_words_per_frame=%llu rgbmask32_stream=%.3fMiB/s measured_stream=%.3fMiB/s stream_margin=%.3fx\n",
	       (unsigned long long)rgbmask_words_per_frame, rgbmask_mibs,
	       opts.measured_stream_mibs,
	       opts.measured_stream_mibs / rgbmask_mibs);
	printf("rgb6_packed_words_per_frame=%llu rgb6_stream=%.3fMiB/s measured_stream=%.3fMiB/s stream_margin=%.3fx\n",
	       (unsigned long long)compact_words_per_frame, compact_mibs,
	       opts.measured_stream_mibs,
	       opts.measured_stream_mibs / compact_mibs);
	printf("frame_period=%.3fus shift=%.3fus dwell_budget=%.3fus dwell_per_row_plane=%.3fus\n",
	       frame_period_us, shift_us, dwell_budget_us,
	       dwell_per_row_plane_us);
	printf("rowcopy_required=%.3fkrows/s rowcopy_hide_required=%.3fkrows/s",
	       row_planes_per_sec / 1000.0, rowcopy_hide_khz);
	if (opts.measured_rowcopy_khz > 0.0)
		printf(" measured_rowcopy=%.3fkrows/s hide_margin=%.3fx",
		       opts.measured_rowcopy_khz,
		       opts.measured_rowcopy_khz / rowcopy_hide_khz);
	printf("\n");
	printf("measured_shift_only_fps=%.3f measured_shift_only_aggregate_fps=%.3f\n",
	       measured_frame_fps, measured_frame_fps * opts.panels);
	printf("target_verdict=%s aggregate_parallel_fps=%.3f target_aggregate_fps=1200.000\n",
	       opts.panel_fps * opts.panels >= 1200.0 ? "PASS" : "MISS",
	       opts.panel_fps * opts.panels);

	return 0;
}
