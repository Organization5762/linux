/*
 * Seed a compact one-byte-per-pixel RGB6 row-plane for RP1 core1 HUB75 tests.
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
#define DEFAULT_SLOT_STRIDE	(32 * 64)

#define ROWS			32
#define COLS			64
#define ROWPLANE_BYTES		(ROWS * COLS)

static int solid_rgb6(const char *name, uint8_t *rgb)
{
	if (!name || !*name)
		return 0;
	if (!strcmp(name, "black")) {
		*rgb = 0;
		return 1;
	}
	if (!strcmp(name, "red")) {
		*rgb = (1U << 0) | (1U << 3);
		return 1;
	}
	if (!strcmp(name, "green")) {
		*rgb = (1U << 1) | (1U << 4);
		return 1;
	}
	if (!strcmp(name, "blue")) {
		*rgb = (1U << 2) | (1U << 5);
		return 1;
	}
	if (!strcmp(name, "white")) {
		*rgb = 0x3f;
		return 1;
	}
	if (!strcmp(name, "yellow")) {
		*rgb = (1U << 0) | (1U << 1) | (1U << 3) | (1U << 4);
		return 1;
	}
	if (!strcmp(name, "cyan")) {
		*rgb = (1U << 1) | (1U << 2) | (1U << 4) | (1U << 5);
		return 1;
	}
	if (!strcmp(name, "magenta")) {
		*rgb = (1U << 0) | (1U << 2) | (1U << 3) | (1U << 5);
		return 1;
	}

	fprintf(stderr, "unknown RP1_HUB75_SEED_SOLID=%s\n", name);
	exit(2);
}

static uint8_t pattern_rgb6(const char *pattern, unsigned int row,
			    unsigned int col, unsigned int seq)
{
	unsigned int phase = (seq + row * 3 + col) & 7;
	uint8_t rgb = 0;

	if (pattern && !strcmp(pattern, "gray")) {
		uint8_t value = (seq + row * 7 + col) & 0x3f;

		return value ^ (value >> 1);
	}

	if (pattern && !strcmp(pattern, "walk"))
		return 1U << ((seq + row + col) % 6);

	if (pattern && strcmp(pattern, "phase")) {
		fprintf(stderr, "unknown RP1_HUB75_SEED_RGB6_PATTERN=%s\n", pattern);
		exit(2);
	}

	if (phase & 1)
		rgb |= 1U << 0; /* R1 */
	if (phase & 2)
		rgb |= 1U << 1; /* G1 */
	if (phase & 4)
		rgb |= 1U << 2; /* B1 */
	if ((phase + row) & 1)
		rgb |= 1U << 3; /* R2 */
	if ((phase + row) & 2)
		rgb |= 1U << 4; /* G2 */
	if ((phase + row) & 4)
		rgb |= 1U << 5; /* B2 */

	return rgb;
}

static void write_row(uint8_t *dst, unsigned int row, unsigned int seq,
		      int solid, uint8_t solid_rgb, uint8_t pattern_mask,
		      const char *pattern)
{
	unsigned int col;

	for (col = 0; col < COLS; col++) {
		uint8_t rgb = 0;

		if (solid) {
			dst[col] = solid_rgb;
			continue;
		}

		rgb = pattern_rgb6(pattern, row, col, seq);
		dst[col] = rgb & pattern_mask;
	}
}

int main(int argc, char **argv)
{
	unsigned int offset = DEFAULT_OFFSET;
	unsigned int slot_count = DEFAULT_SLOT_COUNT;
	unsigned int slot_stride = DEFAULT_SLOT_STRIDE;
	const char *solid_name = getenv("RP1_HUB75_SEED_SOLID");
	const char *pattern_mask_name = getenv("RP1_HUB75_SEED_RGB6_MASK");
	const char *pattern_name = getenv("RP1_HUB75_SEED_RGB6_PATTERN");
	uint8_t solid_rgb = 0;
	uint8_t pattern_mask = 0x3f;
	int solid;
	volatile uint8_t *base;
	int fd;
	void *map;
	unsigned int slot;
	unsigned int row;

	if (argc > 1)
		offset = strtoul(argv[1], NULL, 0);
	if (argc > 2)
		slot_count = strtoul(argv[2], NULL, 0);
	if (argc > 3)
		slot_stride = strtoul(argv[3], NULL, 0);
	solid = solid_rgb6(solid_name, &solid_rgb);
	if (pattern_mask_name && *pattern_mask_name)
		pattern_mask = strtoul(pattern_mask_name, NULL, 0) & 0x3f;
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
		uint8_t *rows = (uint8_t *)(base + offset + slot * slot_stride);

		for (row = 0; row < ROWS; row++)
			write_row(rows + row * COLS, row, slot,
				  solid, solid_rgb, pattern_mask,
				  pattern_name);
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("seeded-rgb6-bytes offset=0x%x slots=%u stride=%u rows=%u cols=%u bytes_per_slot=%u solid=%s rgb6_mask=0x%02x rgb6_pattern=%s\n",
	       offset, slot_count, slot_stride, ROWS, COLS, ROWPLANE_BYTES,
	       solid ? solid_name : "pattern", solid ? 0x3f : pattern_mask,
	       solid ? "solid" : (pattern_name ? pattern_name : "phase"));
	return 0;
}
