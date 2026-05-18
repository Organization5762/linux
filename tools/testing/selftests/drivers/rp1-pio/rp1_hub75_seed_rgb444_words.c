/*
 * Seed compact RGB444 row-pair words for true multi-bit PWM tests.
 *
 * Each 32-bit word stores one HUB75 column for one row pair:
 *   bits 0..11  upper RGB444
 *   bits 16..27 lower RGB444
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

#define ROWPAIRS		32
#define COLS			64
#define ROWPLANE_WORDS		(ROWPAIRS * COLS)
#define ROWPLANE_BYTES		(ROWPLANE_WORDS * sizeof(uint32_t))

static uint16_t pack_rgb444(uint8_t r, uint8_t g, uint8_t b)
{
	uint16_t rq = (uint16_t)(((unsigned int)r * 15U + 127U) / 255U);
	uint16_t gq = (uint16_t)(((unsigned int)g * 15U + 127U) / 255U);
	uint16_t bq = (uint16_t)(((unsigned int)b * 15U + 127U) / 255U);

	return rq | (uint16_t)(gq << 4) | (uint16_t)(bq << 8);
}

static int solid_rgb444(const char *name, uint16_t *rgb)
{
	if (!name || !strcmp(name, "black") || !strcmp(name, "pattern")) {
		*rgb = 0;
		return 1;
	}
	if (!strcmp(name, "red")) {
		*rgb = pack_rgb444(255, 0, 0);
		return 1;
	}
	if (!strcmp(name, "green")) {
		*rgb = pack_rgb444(0, 255, 0);
		return 1;
	}
	if (!strcmp(name, "blue")) {
		*rgb = pack_rgb444(0, 0, 255);
		return 1;
	}
	if (!strcmp(name, "white")) {
		*rgb = pack_rgb444(255, 255, 255);
		return 1;
	}

	fprintf(stderr,
		"unknown RP1_HUB75_SEED_SOLID=%s "
		"(use black, red, green, blue, white)\n",
		name);
	exit(2);
}

static void write_frame(uint32_t *dst, const char *solid_name)
{
	unsigned int row;
	unsigned int col;
	uint16_t solid = 0;

	solid_rgb444(solid_name, &solid);
	for (row = 0; row < ROWPAIRS; row++) {
		for (col = 0; col < COLS; col++)
			dst[row * COLS + col] = solid | ((uint32_t)solid << 16);
	}
}

int main(int argc, char **argv)
{
	unsigned int offset = DEFAULT_OFFSET;
	unsigned int slot_count = DEFAULT_SLOT_COUNT;
	unsigned int slot_stride = DEFAULT_SLOT_STRIDE;
	const char *solid_name = getenv("RP1_HUB75_SEED_SOLID");
	volatile uint8_t *base;
	unsigned int slot;
	uint32_t frame[ROWPLANE_WORDS];
	void *map;
	int fd;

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
	write_frame(frame, solid_name);
	for (slot = 0; slot < slot_count; slot++) {
		memcpy((void *)(base + offset + slot * slot_stride), frame,
		       ROWPLANE_BYTES);
		__sync_synchronize();
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("seeded-rgb444-words offset=0x%x slots=%u stride=%u rows=%u cols=%u bytes_per_slot=%zu solid=%s\n",
	       offset, slot_count, slot_stride, ROWPAIRS, COLS, ROWPLANE_BYTES,
	       solid_name ? solid_name : "black");
	return 0;
}
