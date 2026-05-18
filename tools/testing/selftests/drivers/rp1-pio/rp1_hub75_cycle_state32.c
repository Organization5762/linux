/*
 * Rewrite the STATE32 shared-SRAM rowplane while the RP1 core1 scanner keeps
 * refreshing the panel at its normal high rate.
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
#define DEFAULT_INTERVAL_MS	33

#define ROWS			32
#define COLS			64
#define ROWPLANE_WORDS		(ROWS * COLS)
#define ROWPLANE_BYTES		(ROWPLANE_WORDS * sizeof(uint32_t))

#define GPIO_OE		18
#define GPIO_OE_LEGACY	4
#define GPIO_A		22
#define GPIO_B		26
#define GPIO_C		27
#define GPIO_D		20
#define GPIO_E		24
#define GPIO_R1		5
#define GPIO_G1		13
#define GPIO_B1		6
#define GPIO_R2		12
#define GPIO_G2		16
#define GPIO_B2		23

#define PIN(_gpio)	(1U << (_gpio))
#define PIN_OE		(PIN(GPIO_OE) | PIN(GPIO_OE_LEGACY))
#define PIN_A		PIN(GPIO_A)
#define PIN_B		PIN(GPIO_B)
#define PIN_C		PIN(GPIO_C)
#define PIN_D		PIN(GPIO_D)
#define PIN_E		PIN(GPIO_E)
#define PIN_R1		PIN(GPIO_R1)
#define PIN_G1		PIN(GPIO_G1)
#define PIN_B1		PIN(GPIO_B1)
#define PIN_R2		PIN(GPIO_R2)
#define PIN_G2		PIN(GPIO_G2)
#define PIN_B2		PIN(GPIO_B2)

static const uint32_t row_addr[ROWS] = {
	0, PIN_A, PIN_B, PIN_A | PIN_B,
	PIN_C, PIN_A | PIN_C, PIN_B | PIN_C, PIN_A | PIN_B | PIN_C,
	PIN_D, PIN_A | PIN_D, PIN_B | PIN_D, PIN_A | PIN_B | PIN_D,
	PIN_C | PIN_D, PIN_A | PIN_C | PIN_D,
	PIN_B | PIN_C | PIN_D, PIN_A | PIN_B | PIN_C | PIN_D,
	PIN_E, PIN_A | PIN_E, PIN_B | PIN_E, PIN_A | PIN_B | PIN_E,
	PIN_C | PIN_E, PIN_A | PIN_C | PIN_E, PIN_B | PIN_C | PIN_E,
	PIN_A | PIN_B | PIN_C | PIN_E,
	PIN_D | PIN_E, PIN_A | PIN_D | PIN_E, PIN_B | PIN_D | PIN_E,
	PIN_A | PIN_B | PIN_D | PIN_E, PIN_C | PIN_D | PIN_E,
	PIN_A | PIN_C | PIN_D | PIN_E, PIN_B | PIN_C | PIN_D | PIN_E,
	PIN_A | PIN_B | PIN_C | PIN_D | PIN_E,
};

struct color {
	const char *name;
	uint32_t rgb;
};

static const struct color colors[] = {
	{ "red", PIN_R1 | PIN_R2 },
	{ "green", PIN_G1 | PIN_G2 },
	{ "blue", PIN_B1 | PIN_B2 },
	{ "white", PIN_R1 | PIN_G1 | PIN_B1 | PIN_R2 | PIN_G2 | PIN_B2 },
	{ "black", 0 },
};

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

static void build_solid(uint32_t *buf, uint32_t rgb, int noaddr)
{
	unsigned int row;
	unsigned int col;

	for (row = 0; row < ROWS; row++) {
		uint32_t base = PIN_OE | (noaddr ? 0 : row_addr[row]) | rgb;

		for (col = 0; col < COLS; col++)
			buf[row * COLS + col] = base;
	}
}

static uint8_t wheel_rgb3(unsigned int phase)
{
	switch ((phase >> 3) & 7) {
	case 0:
		return 0x1;
	case 1:
		return 0x5;
	case 2:
		return 0x4;
	case 3:
		return 0x6;
	case 4:
		return 0x2;
	case 5:
		return 0x3;
	case 6:
		return 0x1;
	default:
		return 0x5;
	}
}

static uint8_t psychedelic_rgb(unsigned int col, unsigned int y,
			       unsigned int seq)
{
	int dx = (int)col - (int)((seq * 3U) & 63U);
	int dy = (int)y - (int)((seq * 2U) & 63U);
	unsigned int ripple = (unsigned int)(dx * dx + dy * dy) >> 4;
	unsigned int weave = ((col + seq) ^ (y * 3U + seq * 5U)) & 63U;

	return wheel_rgb3(col * 3U + y * 5U + seq * 7U + ripple + weave);
}

static uint32_t rgb3_to_pins(uint8_t rgb, int lower)
{
	uint32_t pins = 0;

	if (rgb & 0x1)
		pins |= lower ? PIN_R2 : PIN_R1;
	if (rgb & 0x2)
		pins |= lower ? PIN_G2 : PIN_G1;
	if (rgb & 0x4)
		pins |= lower ? PIN_B2 : PIN_B1;

	return pins;
}

static void build_psychedelic(uint32_t *buf, unsigned int seq, int noaddr)
{
	unsigned int row;
	unsigned int col;

	for (row = 0; row < ROWS; row++) {
		uint32_t base = PIN_OE | (noaddr ? 0 : row_addr[row]);

		for (col = 0; col < COLS; col++) {
			uint8_t upper = psychedelic_rgb(col, row, seq);
			uint8_t lower = psychedelic_rgb(col, row + ROWS, seq);

			buf[row * COLS + col] = base |
						rgb3_to_pins(upper, 0) |
						rgb3_to_pins(lower, 1);
		}
	}
}

int main(int argc, char **argv)
{
	unsigned int offset = DEFAULT_OFFSET;
	double seconds = DEFAULT_SECONDS;
	unsigned int interval_ms = DEFAULT_INTERVAL_MS;
	int noaddr = getenv("RP1_HUB75_SEED_NOADDR") != NULL;
	const char *style = getenv("RP1_HUB75_CYCLE_STYLE");
	int psychedelic = style && !strcmp(style, "psychedelic");
	uint32_t frame[ROWPLANE_WORDS];
	volatile uint8_t *base;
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
	if (style && strcmp(style, "solid") && strcmp(style, "psychedelic")) {
		fprintf(stderr, "unknown RP1_HUB75_CYCLE_STYLE=%s "
			"(use solid or psychedelic)\n", style);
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
	deadline = now_s() + seconds;
	while (now_s() < deadline) {
		const struct color *color = &colors[seq % 3];

		if (psychedelic)
			build_psychedelic(frame, seq, noaddr);
		else
			build_solid(frame, color->rgb, noaddr);
		memcpy((void *)(base + offset), frame, ROWPLANE_BYTES);
		__sync_synchronize();
		if (!psychedelic || !(seq % 60)) {
			printf("cycle=%u style=%s color=%s offset=0x%x interval_ms=%u\n",
			       seq, psychedelic ? "psychedelic" : "solid",
			       psychedelic ? "pattern" : color->name,
			       offset, interval_ms);
			fflush(stdout);
		}
		seq++;
		sleep_ms(interval_ms);
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("cycled-state32 updates=%u seconds=%.3f interval_ms=%u noaddr=%d style=%s\n",
	       seq, seconds, interval_ms, noaddr,
	       psychedelic ? "psychedelic" : "solid");
	return 0;
}
