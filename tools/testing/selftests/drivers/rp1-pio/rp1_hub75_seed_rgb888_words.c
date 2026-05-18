/*
 * Seed compact RGB888 row-pair words for true 8-bit-per-channel PWM tests.
 *
 * Each row-pair column stores two 32-bit words:
 *   word 0 bits 0..23: upper RGB888
 *   word 1 bits 0..23: lower RGB888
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
#define DEFAULT_SLOT_STRIDE	(32 * 64 * 2 * sizeof(uint32_t))

#define ROWPAIRS		32
#define COLS			64
#define ROWPAIR_WORDS		(COLS * 2)
#define FRAME_WORDS		(ROWPAIRS * ROWPAIR_WORDS)
#define FRAME_BYTES		(FRAME_WORDS * sizeof(uint32_t))

static uint32_t pack_rgb888(uint8_t r, uint8_t g, uint8_t b)
{
	return (uint32_t)r | ((uint32_t)g << 8) | ((uint32_t)b << 16);
}

static int solid_rgb888(const char *name, uint32_t *rgb)
{
	if (!name || !strcmp(name, "black") || !strcmp(name, "pattern")) {
		*rgb = 0;
		return 1;
	}
	if (!strcmp(name, "red")) {
		*rgb = pack_rgb888(255, 0, 0);
		return 1;
	}
	if (!strcmp(name, "green")) {
		*rgb = pack_rgb888(0, 255, 0);
		return 1;
	}
	if (!strcmp(name, "blue")) {
		*rgb = pack_rgb888(0, 0, 255);
		return 1;
	}
	if (!strcmp(name, "white")) {
		*rgb = pack_rgb888(255, 255, 255);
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
	uint32_t solid = 0;

	solid_rgb888(solid_name, &solid);
	for (row = 0; row < ROWPAIRS; row++) {
		for (col = 0; col < COLS; col++) {
			unsigned int i = row * ROWPAIR_WORDS + col * 2;

			dst[i + 0] = solid;
			dst[i + 1] = solid;
		}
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
	uint32_t frame[FRAME_WORDS];
	void *map;
	int fd;

	if (argc > 1)
		offset = strtoul(argv[1], NULL, 0);
	if (argc > 2)
		slot_count = strtoul(argv[2], NULL, 0);
	if (argc > 3)
		slot_stride = strtoul(argv[3], NULL, 0);
	if (!slot_count || slot_stride < FRAME_BYTES ||
	    offset >= RP1_SRAM_MAP_SIZE ||
	    offset + (slot_count - 1) * slot_stride + FRAME_BYTES >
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
		       FRAME_BYTES);
		__sync_synchronize();
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("seeded-rgb888-words offset=0x%x slots=%u stride=%u rows=%u cols=%u bytes_per_slot=%zu solid=%s\n",
	       offset, slot_count, slot_stride, ROWPAIRS, COLS, FRAME_BYTES,
	       solid_name ? solid_name : "black");
	return 0;
}
