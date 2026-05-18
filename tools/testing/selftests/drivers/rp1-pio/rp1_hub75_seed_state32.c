/*
 * Seed 32-bit per-pixel GPIO state rows for core1 direct-PROC_RIO tests.
 *
 * Each word contains the row address, OE blanking bit and RGB pins, but not
 * CLK or LAT.  This keeps one SRAM word per shifted pixel while avoiding an
 * ORR in the core1 pixel loop.
 */

#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define RP1_SRAM_HOST_BASE	0x1f00400000ULL
#define RP1_SRAM_MAP_SIZE	0x10000
#define DEFAULT_OFFSET		0xc000
#define DEFAULT_SLOT_COUNT	1
#define DEFAULT_SLOT_STRIDE	(32 * 64 * sizeof(uint32_t))

#define ROWS			32
#define COLS			64
#define ROWPLANE_BYTES		(ROWS * COLS * sizeof(uint32_t))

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

static uint32_t rgb6_to_pins(uint8_t rgb6)
{
	uint32_t rgb = 0;

	if (rgb6 & (1U << 0))
		rgb |= PIN_R1;
	if (rgb6 & (1U << 1))
		rgb |= PIN_G1;
	if (rgb6 & (1U << 2))
		rgb |= PIN_B1;
	if (rgb6 & (1U << 3))
		rgb |= PIN_R2;
	if (rgb6 & (1U << 4))
		rgb |= PIN_G2;
	if (rgb6 & (1U << 5))
		rgb |= PIN_B2;

	return rgb;
}

static uint8_t bayer8(unsigned int row, unsigned int col)
{
	static const uint8_t matrix[8][8] = {
		{ 0, 32, 8, 40, 2, 34, 10, 42 },
		{ 48, 16, 56, 24, 50, 18, 58, 26 },
		{ 12, 44, 4, 36, 14, 46, 6, 38 },
		{ 60, 28, 52, 20, 62, 30, 54, 22 },
		{ 3, 35, 11, 43, 1, 33, 9, 41 },
		{ 51, 19, 59, 27, 49, 17, 57, 25 },
		{ 15, 47, 7, 39, 13, 45, 5, 37 },
		{ 63, 31, 55, 23, 61, 29, 53, 21 },
	};

	return matrix[row & 7][col & 7];
}

static int parse_level(const char *name, uint8_t *level)
{
	char *end;
	unsigned long value;

	if (!name || !*name)
		return 0;

	errno = 0;
	value = strtoul(name, &end, 0);
	if (errno || *end || value > 255) {
		fprintf(stderr,
			"unknown RP1_HUB75_SEED_RED_LEVEL=%s "
			"(use 0..255)\n",
			name);
		exit(2);
	}

	*level = value;
	return 1;
}

static uint8_t phase_graycode(unsigned int phase)
{
	return phase ^ (phase >> 1);
}

static uint8_t pattern_rgb6(const char *pattern, unsigned int row,
			    unsigned int col, unsigned int seq)
{
	unsigned int phase = (seq + row * 3 + col) & 7;
	unsigned int lower_phase = (phase + row) & 7;
	uint8_t rgb = 0;

	if (pattern && !strcmp(pattern, "gray")) {
		uint8_t value = (seq + row * 7 + col) & 0x3f;

		return value ^ (value >> 1);
	}

	if (pattern && !strcmp(pattern, "walk"))
		return 1U << ((seq + row + col) % 6);

	if (pattern && !strcmp(pattern, "phase-stagger")) {
		if (phase & 1)
			rgb |= 1U << 0;
		if (phase & 2)
			rgb |= 1U << 1;
		if (phase & 4)
			rgb |= 1U << 2;
		if (phase & 2)
			rgb |= 1U << 3;
		if (phase & 4)
			rgb |= 1U << 4;
		if (phase & 1)
			rgb |= 1U << 5;

		return rgb;
	}

	if (pattern && !strcmp(pattern, "phase-redstagger")) {
		if (phase & 1)
			rgb |= 1U << 0;
		if (phase & 2)
			rgb |= 1U << 1;
		if (phase & 4)
			rgb |= 1U << 2;
		if (phase & 2)
			rgb |= 1U << 3;
		if ((phase + row) & 2)
			rgb |= 1U << 4;
		if ((phase + row) & 4)
			rgb |= 1U << 5;

		return rgb;
	}

	if (pattern && !strcmp(pattern, "phase-graycode")) {
		unsigned int upper_gray = phase_graycode(phase);
		unsigned int lower_gray = phase_graycode(lower_phase);

		if (upper_gray & 1)
			rgb |= 1U << 0;
		if (upper_gray & 2)
			rgb |= 1U << 1;
		if (upper_gray & 4)
			rgb |= 1U << 2;
		if (lower_gray & 1)
			rgb |= 1U << 3;
		if (lower_gray & 2)
			rgb |= 1U << 4;
		if (lower_gray & 4)
			rgb |= 1U << 5;

		return rgb;
	}

	if (pattern && !strcmp(pattern, "phase-graycode-redguard")) {
		unsigned int upper_gray = phase_graycode(phase);
		unsigned int lower_gray = phase_graycode(lower_phase);

		if (upper_gray & 2)
			rgb |= 1U << 0;
		if (upper_gray & 1)
			rgb |= 1U << 1;
		if (upper_gray & 4)
			rgb |= 1U << 2;
		if (lower_gray & 2)
			rgb |= 1U << 3;
		if (lower_gray & 1)
			rgb |= 1U << 4;
		if (lower_gray & 4)
			rgb |= 1U << 5;

		return rgb;
	}

	if (pattern && !strcmp(pattern, "phase-graycode-pairguard")) {
		unsigned int upper_gray = phase_graycode(phase);
		unsigned int lower_pairguard_phase = (phase + ((row & 1) ? 4 : 0)) & 7;
		unsigned int lower_gray = phase_graycode(lower_pairguard_phase);

		if (upper_gray & 1)
			rgb |= 1U << 0;
		if (upper_gray & 2)
			rgb |= 1U << 1;
		if (upper_gray & 4)
			rgb |= 1U << 2;
		if (lower_gray & 1)
			rgb |= 1U << 4;
		if (lower_gray & 2)
			rgb |= 1U << 5;
		if (lower_gray & 4)
			rgb |= 1U << 3;

		return rgb;
	}

	if (pattern && strcmp(pattern, "phase")) {
		fprintf(stderr,
			"unknown RP1_HUB75_SEED_STATE32_PATTERN=%s "
			"(use phase, phase-stagger, phase-redstagger, "
			"phase-graycode, phase-graycode-redguard, "
			"phase-graycode-pairguard, gray, walk)\n",
			pattern);
		exit(2);
	}

	if (phase & 1)
		rgb |= 1U << 0;
	if (phase & 2)
		rgb |= 1U << 1;
	if (phase & 4)
		rgb |= 1U << 2;
	if (lower_phase & 1)
		rgb |= 1U << 3;
	if (lower_phase & 2)
		rgb |= 1U << 4;
	if (lower_phase & 4)
		rgb |= 1U << 5;

	return rgb;
}

static int solid_rgb_mask(const char *name, uint32_t *rgb)
{
	if (!name || !strcmp(name, "pattern"))
		return 0;
	if (!strcmp(name, "black")) {
		*rgb = 0;
		return 1;
	}
	if (!strcmp(name, "red")) {
		*rgb = PIN_R1 | PIN_R2;
		return 1;
	}
	if (!strcmp(name, "green")) {
		*rgb = PIN_G1 | PIN_G2;
		return 1;
	}
	if (!strcmp(name, "blue")) {
		*rgb = PIN_B1 | PIN_B2;
		return 1;
	}
	if (!strcmp(name, "white")) {
		*rgb = PIN_R1 | PIN_G1 | PIN_B1 | PIN_R2 | PIN_G2 | PIN_B2;
		return 1;
	}
	if (!strcmp(name, "yellow")) {
		*rgb = PIN_R1 | PIN_G1 | PIN_R2 | PIN_G2;
		return 1;
	}
	if (!strcmp(name, "cyan")) {
		*rgb = PIN_G1 | PIN_B1 | PIN_G2 | PIN_B2;
		return 1;
	}
	if (!strcmp(name, "magenta")) {
		*rgb = PIN_R1 | PIN_B1 | PIN_R2 | PIN_B2;
		return 1;
	}

	fprintf(stderr,
		"unknown RP1_HUB75_SEED_SOLID=%s "
		"(use pattern, black, red, green, blue, white, yellow, cyan, magenta)\n",
		name);
	exit(2);
}

static uint8_t rgb6_pattern_mask(const char *name)
{
	char *end;
	unsigned long value;

	if (!name || !*name)
		return 0x3f;

	errno = 0;
	value = strtoul(name, &end, 0);
	if (errno || *end || value > 0x3f) {
		fprintf(stderr,
			"unknown RP1_HUB75_SEED_RGB6_MASK=%s "
			"(use a 6-bit value, for example 0x09)\n",
			name);
		exit(2);
	}

	return value;
}

static void write_row(uint32_t *dst, unsigned int row, unsigned int seq,
		      int noaddr, int zerorgb, const char *solid_name,
		      const char *pattern_name, uint8_t pattern_mask,
		      int use_red_level, uint8_t red_level)
{
	unsigned int col;
	uint32_t addr = noaddr ? 0 : row_addr[row];
	uint32_t solid_rgb = 0;
	int use_solid = solid_rgb_mask(solid_name, &solid_rgb);

	for (col = 0; col < COLS; col++) {
		uint32_t rgb;

		if (use_red_level) {
			uint8_t threshold = bayer8(row, col) * 4;

			rgb = red_level > threshold ? (PIN_R1 | PIN_R2) : 0;
		} else if (use_solid) {
			rgb = solid_rgb;
		} else {
			rgb = rgb6_to_pins(pattern_rgb6(pattern_name, row, col, seq) &
					   pattern_mask);
		}

		dst[col] = PIN_OE | addr |
			   (zerorgb ? 0 : rgb);
	}
}

int main(int argc, char **argv)
{
	unsigned int offset = DEFAULT_OFFSET;
	unsigned int slot_count = DEFAULT_SLOT_COUNT;
	unsigned int slot_stride = DEFAULT_SLOT_STRIDE;
	volatile uint8_t *base;
	int fd;
	void *map;
	unsigned int slot;
	unsigned int row;
	int noaddr = getenv("RP1_HUB75_SEED_NOADDR") != NULL;
	int zerorgb = getenv("RP1_HUB75_SEED_ZERORGB") != NULL;
	const char *solid_name = getenv("RP1_HUB75_SEED_SOLID");
	const char *pattern_name = getenv("RP1_HUB75_SEED_STATE32_PATTERN");
	const char *pattern_mask_name = getenv("RP1_HUB75_SEED_RGB6_MASK");
	const char *red_level_name = getenv("RP1_HUB75_SEED_RED_LEVEL");
	uint8_t pattern_mask = rgb6_pattern_mask(pattern_mask_name);
	uint8_t red_level = 0;
	int use_red_level = parse_level(red_level_name, &red_level);

	if (argc > 1)
		offset = strtoul(argv[1], NULL, 0);
	if (argc > 2)
		slot_count = strtoul(argv[2], NULL, 0);
	if (argc > 3)
		slot_stride = strtoul(argv[3], NULL, 0);
	if (!slot_count || slot_stride < ROWPLANE_BYTES ||
	    offset >= RP1_SRAM_MAP_SIZE ||
	    offset + (slot_count - 1) * slot_stride + ROWPLANE_BYTES >
		    RP1_SRAM_MAP_SIZE) {
		fprintf(stderr, "offset out of mapped SRAM range\n");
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
	for (slot = 0; slot < slot_count; slot++) {
		uint32_t *rows = (uint32_t *)(base + offset + slot * slot_stride);

		for (row = 0; row < ROWS; row++)
			write_row(rows + row * COLS, row, slot, noaddr,
				  zerorgb, solid_name, pattern_name,
				  pattern_mask, use_red_level, red_level);
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("seeded-state32 offset=0x%x slots=%u stride=%u rows=%u cols=%u bytes_per_slot=%zu noaddr=%d zerorgb=%d solid=%s pattern=%s rgb6_mask=0x%02x red_level=%s\n",
	       offset, slot_count, slot_stride, ROWS, COLS, ROWPLANE_BYTES,
	       noaddr, zerorgb, solid_name ? solid_name : "pattern",
	       pattern_name ? pattern_name : "phase", pattern_mask,
	       use_red_level ? red_level_name : "off");
	return 0;
}
