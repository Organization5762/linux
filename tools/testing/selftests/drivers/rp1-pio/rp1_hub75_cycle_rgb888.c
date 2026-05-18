/*
 * Animate compact RGB888 row-pair words while the RP1 core1 true-PWM scanner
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
#define DEFAULT_SECONDS		30.0
#define DEFAULT_INTERVAL_MS	8
#define DEFAULT_RAMP_SECONDS	10.0
#define DEFAULT_VALUE_FLOOR	210U

#define ROWPAIRS		32
#define COLS			64
#define ROWPAIR_WORDS		(COLS * 2)
#define FRAME_WORDS		(ROWPAIRS * ROWPAIR_WORDS)
#define FRAME_BYTES		(FRAME_WORDS * sizeof(uint32_t))

static unsigned int value_floor = DEFAULT_VALUE_FLOOR;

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

static uint32_t pack_rgb888(uint8_t r, uint8_t g, uint8_t b)
{
	return (uint32_t)r | ((uint32_t)g << 8) | ((uint32_t)b << 16);
}

static uint32_t pattern_rgb888(unsigned int col, unsigned int y,
			       unsigned int seq)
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

	return pack_rgb888(r, g, b);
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

static void hue_ramp_rgb888(double elapsed, double ramp_seconds,
			    uint8_t *r, uint8_t *g, uint8_t *b)
{
	unsigned int wheel;
	uint8_t hue;

	if (ramp_seconds <= 0.0)
		ramp_seconds = DEFAULT_RAMP_SECONDS;

	wheel = (unsigned int)((elapsed / ramp_seconds) * 256.0);
	hue = (uint8_t)(wheel & 0xffU);
	hsv_to_rgb(hue, 255, 255, r, g, b);
}

static void build_solid_frame(uint32_t *dst, uint8_t r, uint8_t g, uint8_t b)
{
	unsigned int row;
	unsigned int col;
	uint32_t packed = pack_rgb888(r, g, b);

	for (row = 0; row < ROWPAIRS; row++) {
		for (col = 0; col < COLS; col++) {
			unsigned int i = row * ROWPAIR_WORDS + col * 2;

			dst[i + 0] = packed;
			dst[i + 1] = packed;
		}
	}
}

static void build_frame(uint32_t *dst, unsigned int seq)
{
	unsigned int row;
	unsigned int col;

	for (row = 0; row < ROWPAIRS; row++) {
		for (col = 0; col < COLS; col++) {
			unsigned int i = row * ROWPAIR_WORDS + col * 2;

			dst[i + 0] = pattern_rgb888(col, row, seq);
			dst[i + 1] = pattern_rgb888(col, row + ROWPAIRS, seq);
		}
	}
}

static double ramp_seconds_from_env(void)
{
	const char *value = getenv("RP1_HUB75_RGB888_RAMP_SECONDS");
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
	const char *value = getenv("RP1_HUB75_RGB888_VALUE_FLOOR");
	unsigned long floor;

	if (!value || !*value)
		return DEFAULT_VALUE_FLOOR;

	floor = strtoul(value, NULL, 0);
	if (floor > 255UL)
		return DEFAULT_VALUE_FLOOR;

	return (unsigned int)floor;
}

int main(int argc, char **argv)
{
	unsigned int offset = DEFAULT_OFFSET;
	double seconds = DEFAULT_SECONDS;
	unsigned int interval_ms = DEFAULT_INTERVAL_MS;
	const char *style = getenv("RP1_HUB75_RGB888_STYLE");
	int use_rgb_ramp = 0;
	int use_hue_ramp = 0;
	double ramp_seconds = ramp_seconds_from_env();
	uint32_t frame[FRAME_WORDS];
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
	value_floor = value_floor_from_env();
	if (!style || !*style || !strcmp(style, "psychedelic")) {
		style = "psychedelic";
	} else if (!strcmp(style, "rgb-ramp")) {
		use_rgb_ramp = 1;
	} else if (!strcmp(style, "hue-ramp")) {
		use_hue_ramp = 1;
	} else {
		fprintf(stderr,
			"unknown RP1_HUB75_RGB888_STYLE=%s "
			"(use psychedelic, rgb-ramp, or hue-ramp)\n",
			style);
		return 2;
	}
	if (offset >= RP1_SRAM_MAP_SIZE ||
	    offset + FRAME_BYTES > RP1_SRAM_MAP_SIZE) {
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

		if (use_hue_ramp) {
			uint8_t r;
			uint8_t g;
			uint8_t b;

			hue_ramp_rgb888(elapsed, ramp_seconds, &r, &g, &b);
			build_solid_frame(frame, r, g, b);
		} else if (use_rgb_ramp) {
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
		memcpy((void *)(base + offset), frame, FRAME_BYTES);
		__sync_synchronize();
		if (!(seq % 60)) {
			printf("cycle=%u style=rgb888-%s offset=0x%x interval_ms=%u ramp_seconds=%.3f value_floor=%u\n",
			       seq, style, offset, interval_ms, ramp_seconds,
			       value_floor);
			fflush(stdout);
		}
		seq++;
		sleep_ms(interval_ms);
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("cycled-rgb888 updates=%u seconds=%.3f interval_ms=%u style=%s ramp_seconds=%.3f value_floor=%u\n",
	       seq, seconds, interval_ms, style, ramp_seconds, value_floor);
	return 0;
}
