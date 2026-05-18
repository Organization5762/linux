/*
 * Animate compact RGB333 row-pair words while the RP1 core1 true-PWM scanner
 * refreshes the panel.
 */

#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define RP1_SRAM_HOST_BASE	0x1f00400000ULL
#define RP1_SRAM_MAP_SIZE	0x10000
#define DEFAULT_OFFSET		0xc000
#define DEFAULT_SECONDS		5.0
#define DEFAULT_INTERVAL_MS	16

#define ROWPAIRS		32
#define COLS			64
#define ROWPLANE_WORDS		(ROWPAIRS * COLS)
#define ROWPLANE_BYTES		(ROWPLANE_WORDS * sizeof(uint32_t))
#define DEFAULT_RAMP_SECONDS	10.0
#define DEFAULT_VALUE_FLOOR	220U

enum rgb333_color_profile {
	RGB333_COLOR_LINEAR,
	RGB333_COLOR_GAMMA22,
	RGB333_COLOR_CIE1931,
};

static enum rgb333_color_profile color_profile = RGB333_COLOR_GAMMA22;
static const char *color_profile_name = "gamma22";
static unsigned int value_floor = DEFAULT_VALUE_FLOOR;
static int temporal_rgb888;
static uint16_t temporal_accum[ROWPAIRS][COLS][6];

static uint8_t tri8(unsigned int x)
{
	x &= 0xff;

	return x < 128 ? (uint8_t)(x * 2U) : (uint8_t)((255U - x) * 2U);
}

static double now_s(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (double)ts.tv_sec + (double)ts.tv_nsec / 1000000000.0;
}

static void sleep_ms(unsigned int ms)
{
	struct timespec ts = {
		.tv_sec = ms / 1000,
		.tv_nsec = (long)(ms % 1000) * 1000000L,
	};

	while (nanosleep(&ts, &ts) && errno == EINTR)
		;
}

static void hsv_to_rgb(uint8_t h, uint8_t s, uint8_t v,
		       uint8_t *r, uint8_t *g, uint8_t *b)
{
	uint8_t region = h / 43U;
	uint8_t remainder = (uint8_t)((h - region * 43U) * 6U);
	uint8_t p = (uint8_t)(((unsigned int)v * (255U - s)) >> 8);
	uint8_t q = (uint8_t)(((unsigned int)v *
			       (255U - (((unsigned int)s * remainder) >> 8))) >> 8);
	uint8_t t = (uint8_t)(((unsigned int)v *
			       (255U - (((unsigned int)s *
					 (255U - remainder)) >> 8))) >> 8);

	switch (region) {
	case 0:
		*r = v;
		*g = t;
		*b = p;
		break;
	case 1:
		*r = q;
		*g = v;
		*b = p;
		break;
	case 2:
		*r = p;
		*g = v;
		*b = t;
		break;
	case 3:
		*r = p;
		*g = q;
		*b = v;
		break;
	case 4:
		*r = t;
		*g = p;
		*b = v;
		break;
	default:
		*r = v;
		*g = p;
		*b = q;
		break;
	}
}

static uint16_t pack_rgb333_levels(uint8_t r, uint8_t g, uint8_t b)
{
	return r | (uint16_t)(g << 3) | (uint16_t)(b << 6);
}

static uint8_t threshold_level(uint8_t channel, const uint8_t threshold[7])
{
	uint8_t level = 0;

	while (level < 7 && channel >= threshold[level])
		level++;

	return level;
}

static uint8_t gamma22_level(uint8_t channel)
{
	static const uint8_t threshold[7] = {
		77, 127, 160, 187, 209, 229, 247,
	};

	return threshold_level(channel, threshold);
}

static uint8_t cie1931_level(uint8_t channel)
{
	static const uint8_t threshold[7] = {
		83, 137, 170, 194, 215, 233, 248,
	};

	return threshold_level(channel, threshold);
}

static uint8_t rgb333_level(uint8_t channel)
{
	switch (color_profile) {
	case RGB333_COLOR_GAMMA22:
		return gamma22_level(channel);
	case RGB333_COLOR_CIE1931:
		return cie1931_level(channel);
	case RGB333_COLOR_LINEAR:
	default:
		return (uint8_t)(((unsigned int)channel * 7U + 127U) / 255U);
	}
}

static uint8_t temporal_rgb888_level(unsigned int row, unsigned int col,
				     unsigned int channel, uint8_t value)
{
	uint16_t *accum = &temporal_accum[row][col][channel];
	unsigned int total = (unsigned int)*accum + (unsigned int)value * 7U;
	uint8_t level = (uint8_t)(total / 255U);

	if (level > 7U)
		level = 7U;
	*accum = (uint16_t)(total - (unsigned int)level * 255U);

	return level;
}

static uint16_t pack_rgb333(unsigned int row, unsigned int col,
			    unsigned int channel_base, uint8_t r, uint8_t g,
			    uint8_t b)
{
	if (temporal_rgb888) {
		return pack_rgb333_levels(
			temporal_rgb888_level(row, col, channel_base + 0, r),
			temporal_rgb888_level(row, col, channel_base + 1, g),
			temporal_rgb888_level(row, col, channel_base + 2, b));
	}

	return pack_rgb333_levels(rgb333_level(r), rgb333_level(g),
				  rgb333_level(b));
}

static uint16_t pattern_rgb333(unsigned int col, unsigned int y,
			       unsigned int seq, unsigned int rowpair,
			       unsigned int channel_base)
{
	uint8_t r;
	uint8_t g;
	uint8_t b;
	unsigned int cx = (seq * 5U) & 0xff;
	unsigned int cy = (seq * 3U) & 0xff;
	unsigned int dx = ((col * 4U) - cx) & 0xff;
	unsigned int dy = ((y * 4U) - cy) & 0xff;
	unsigned int ripple = (dx * dx + dy * dy) >> 7;
	unsigned int twist = ((col * 11U) ^ (y * 13U) ^ (seq * 9U)) & 0xff;
	uint8_t hue = (uint8_t)(col * 5U + y * 7U + seq * 4U + ripple + twist);
	uint8_t value = (uint8_t)(value_floor +
				  (((unsigned int)tri8(col * 3U + y * 5U +
						       seq * 7U) *
				    (255U - value_floor)) / 255U));

	hsv_to_rgb(hue, 255, value, &r, &g, &b);

	return pack_rgb333(rowpair, col, channel_base, r, g, b);
}

static void ramp_rgb888(unsigned int color, double phase, uint8_t *r,
			uint8_t *g, uint8_t *b)
{
	unsigned int value;

	*r = 0;
	*g = 0;
	*b = 0;

	if (phase < 0.0)
		phase = 0.0;
	if (phase > 1.0)
		phase = 1.0;
	value = (unsigned int)(phase * 255.0 + 0.5);
	if (value > 255U)
		value = 255U;

	switch (color % 3U) {
	case 0:
		*r = (uint8_t)value;
		break;
	case 1:
		*g = (uint8_t)value;
		break;
	default:
		*b = (uint8_t)value;
		break;
	}
}

static void build_solid_frame(uint32_t *dst, uint8_t r, uint8_t g, uint8_t b)
{
	unsigned int row;
	unsigned int col;

	for (row = 0; row < ROWPAIRS; row++) {
		for (col = 0; col < COLS; col++) {
			uint16_t upper = pack_rgb333(row, col, 0, r, g, b);
			uint16_t lower = pack_rgb333(row, col, 3, r, g, b);

			dst[row * COLS + col] = upper | ((uint32_t)lower << 16);
		}
	}
}

static void build_frame(uint32_t *dst, unsigned int seq)
{
	unsigned int row;
	unsigned int col;

	for (row = 0; row < ROWPAIRS; row++) {
		for (col = 0; col < COLS; col++) {
			uint16_t upper = pattern_rgb333(col, row, seq, row, 0);
			uint16_t lower = pattern_rgb333(col, row + ROWPAIRS,
							seq, row, 3);

			dst[row * COLS + col] = upper | ((uint32_t)lower << 16);
		}
	}
}

static double ramp_seconds_from_env(void)
{
	const char *value = getenv("RP1_HUB75_RGB333_RAMP_SECONDS");
	double seconds;

	if (!value || !*value)
		return DEFAULT_RAMP_SECONDS;

	seconds = strtod(value, NULL);
	if (seconds <= 0.0)
		return DEFAULT_RAMP_SECONDS;

	return seconds;
}

static unsigned int value_floor_from_env(void)
{
	const char *value = getenv("RP1_HUB75_RGB333_VALUE_FLOOR");
	unsigned long floor;

	if (!value || !*value)
		return DEFAULT_VALUE_FLOOR;

	floor = strtoul(value, NULL, 0);
	if (floor > 255UL)
		return DEFAULT_VALUE_FLOOR;

	return (unsigned int)floor;
}

static int color_profile_from_env(void)
{
	const char *profile = getenv("RP1_HUB75_RGB333_COLOR_PROFILE");

	if (!profile || !*profile || !strcmp(profile, "gamma22") ||
	    !strcmp(profile, "vivid")) {
		color_profile = RGB333_COLOR_GAMMA22;
		color_profile_name = "gamma22";
		return 0;
	}

	if (!strcmp(profile, "cie1931") || !strcmp(profile, "hzeller")) {
		color_profile = RGB333_COLOR_CIE1931;
		color_profile_name = "cie1931";
		return 0;
	}

	if (!strcmp(profile, "linear")) {
		color_profile = RGB333_COLOR_LINEAR;
		color_profile_name = "linear";
		return 0;
	}

	fprintf(stderr,
		"unknown RP1_HUB75_RGB333_COLOR_PROFILE=%s "
		"(use gamma22, cie1931, or linear)\n",
		profile);
	return -1;
}

static int bool_env_enabled(const char *name)
{
	const char *value = getenv(name);

	if (!value || !*value || !strcmp(value, "0") || !strcmp(value, "false") ||
	    !strcmp(value, "no"))
		return 0;

	return 1;
}

int main(int argc, char **argv)
{
	unsigned int offset = DEFAULT_OFFSET;
	double seconds = DEFAULT_SECONDS;
	unsigned int interval_ms = DEFAULT_INTERVAL_MS;
	const char *style = getenv("RP1_HUB75_RGB333_STYLE");
	int use_rgb_ramp = 0;
	double ramp_seconds = ramp_seconds_from_env();
	uint32_t frame[ROWPLANE_WORDS];
	volatile uint8_t *base;
	double start_time;
	double deadline;
	unsigned int seq = 0;
	void *map;
	int fd;

	if (argc > 1)
		offset = strtoul(argv[1], NULL, 0);
	if (argc > 2)
		seconds = strtod(argv[2], NULL);
	if (argc > 3)
		interval_ms = strtoul(argv[3], NULL, 0);
	if (!interval_ms)
		interval_ms = 1;
	if (color_profile_from_env())
		return 2;
	value_floor = value_floor_from_env();
	temporal_rgb888 = bool_env_enabled("RP1_HUB75_RGB333_TEMPORAL_RGB888");
	if (!style || !*style || !strcmp(style, "psychedelic")) {
		style = "psychedelic";
	} else if (!strcmp(style, "rgb-ramp")) {
		use_rgb_ramp = 1;
	} else {
		fprintf(stderr,
			"unknown RP1_HUB75_RGB333_STYLE=%s "
			"(use psychedelic or rgb-ramp)\n",
			style);
		return 2;
	}
	if (offset >= RP1_SRAM_MAP_SIZE ||
	    offset + ROWPLANE_BYTES > RP1_SRAM_MAP_SIZE) {
		fprintf(stderr, "offset outside RP1 SRAM BAR window\n");
		return 2;
	}

	fd = open("/dev/mem", O_RDWR | O_SYNC);
	if (fd < 0) {
		perror("/dev/mem");
		return 1;
	}

	map = mmap(NULL, RP1_SRAM_MAP_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED,
		   fd, RP1_SRAM_HOST_BASE);
	close(fd);
	if (map == MAP_FAILED) {
		perror("mmap");
		return 1;
	}

	base = map;
	start_time = now_s();
	deadline = start_time + seconds;
	while (now_s() < deadline) {
		double elapsed = now_s() - start_time;

		if (use_rgb_ramp) {
			unsigned int color = (unsigned int)(elapsed / ramp_seconds);
			double phase = (elapsed - color * ramp_seconds) / ramp_seconds;
			uint8_t r;
			uint8_t g;
			uint8_t b;

			ramp_rgb888(color, phase, &r, &g, &b);
			build_solid_frame(frame, r, g, b);
		} else {
			build_frame(frame, seq);
		}
		memcpy((void *)(base + offset), frame, ROWPLANE_BYTES);
		__sync_synchronize();
		if (!(seq % 60)) {
			printf("cycle=%u style=rgb333-%s offset=0x%x interval_ms=%u ramp_seconds=%.3f color_profile=%s value_floor=%u temporal_rgb888=%d\n",
			       seq, style, offset, interval_ms, ramp_seconds,
			       color_profile_name, value_floor, temporal_rgb888);
			fflush(stdout);
		}
		seq++;
		sleep_ms(interval_ms);
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("cycled-rgb333 updates=%u seconds=%.3f interval_ms=%u style=%s ramp_seconds=%.3f color_profile=%s value_floor=%u temporal_rgb888=%d\n",
	       seq, seconds, interval_ms, style, ramp_seconds,
	       color_profile_name, value_floor, temporal_rgb888);
	return 0;
}
