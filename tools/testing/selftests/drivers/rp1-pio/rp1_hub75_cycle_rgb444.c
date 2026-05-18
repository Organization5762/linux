/*
 * Animate compact RGB444 row-pair words while the RP1 core1 true-PWM scanner
 * refreshes the panel.  This intentionally does not dither: each LED receives
 * one real 4-bit PWM level per channel.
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

#define ROWPAIRS		32
#define COLS			64
#define ROWPLANE_WORDS		(ROWPAIRS * COLS)
#define ROWPLANE_BYTES		(ROWPLANE_WORDS * sizeof(uint32_t))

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

static uint16_t pack_rgb444_levels(uint8_t r, uint8_t g, uint8_t b)
{
	return r | (uint16_t)(g << 4) | (uint16_t)(b << 8);
}

static uint16_t ramp_rgb444(unsigned int color, double phase)
{
	unsigned int level;
	uint8_t r = 0;
	uint8_t g = 0;
	uint8_t b = 0;

	if (phase < 0.0)
		phase = 0.0;
	if (phase > 1.0)
		phase = 1.0;
	level = (unsigned int)(phase * 15.0 + 0.5);
	if (level > 15U)
		level = 15U;

	switch (color % 3U) {
	case 0:
		r = (uint8_t)level;
		break;
	case 1:
		g = (uint8_t)level;
		break;
	default:
		b = (uint8_t)level;
		break;
	}

	return pack_rgb444_levels(r, g, b);
}

static void build_solid_frame(uint32_t *dst, uint16_t rgb)
{
	unsigned int row;
	unsigned int col;
	uint32_t packed = rgb | ((uint32_t)rgb << 16);

	for (row = 0; row < ROWPAIRS; row++)
		for (col = 0; col < COLS; col++)
			dst[row * COLS + col] = packed;
}

static double ramp_seconds_from_env(void)
{
	const char *value = getenv("RP1_HUB75_RGB444_RAMP_SECONDS");
	double seconds;

	if (!value || !*value)
		return DEFAULT_RAMP_SECONDS;

	seconds = strtod(value, NULL);
	if (seconds <= 0.0)
		return DEFAULT_RAMP_SECONDS;

	return seconds;
}

int main(int argc, char **argv)
{
	unsigned int offset = DEFAULT_OFFSET;
	double seconds = DEFAULT_SECONDS;
	unsigned int interval_ms = DEFAULT_INTERVAL_MS;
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
		unsigned int color = (unsigned int)(elapsed / ramp_seconds);
		double phase = (elapsed - color * ramp_seconds) / ramp_seconds;

		build_solid_frame(frame, ramp_rgb444(color, phase));
		memcpy((void *)(base + offset), frame, ROWPLANE_BYTES);
		__sync_synchronize();
		if (!(seq % 60)) {
			printf("cycle=%u style=rgb444-rgb-ramp offset=0x%x interval_ms=%u ramp_seconds=%.3f\n",
			       seq, offset, interval_ms, ramp_seconds);
			fflush(stdout);
		}
		seq++;
		sleep_ms(interval_ms);
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("cycled-rgb444 updates=%u seconds=%.3f interval_ms=%u ramp_seconds=%.3f\n",
	       seq, seconds, interval_ms, ramp_seconds);
	return 0;
}
