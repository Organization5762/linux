/*
 * Seed compact RGB333 row-pair words for true multi-bit PWM tests.
 *
 * Each 32-bit word stores one HUB75 column for one row pair:
 *   bits 0..8   upper RGB333
 *   bits 16..24 lower RGB333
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

static uint8_t tri8(unsigned int x)
{
	x &= 0xff;

	return x < 128 ? (uint8_t)(x * 2U) : (uint8_t)((255U - x) * 2U);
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

static uint16_t pack_rgb333(uint8_t r, uint8_t g, uint8_t b)
{
	uint16_t rq = (uint16_t)(((unsigned int)r * 7U + 127U) / 255U);
	uint16_t gq = (uint16_t)(((unsigned int)g * 7U + 127U) / 255U);
	uint16_t bq = (uint16_t)(((unsigned int)b * 7U + 127U) / 255U);

	return rq | (uint16_t)(gq << 3) | (uint16_t)(bq << 6);
}

static int solid_rgb333(const char *name, uint16_t *rgb)
{
	const char *red_level_name = getenv("RP1_HUB75_SEED_RED3_LEVEL");
	char *end;
	unsigned long red_level;

	if (red_level_name && *red_level_name) {
		errno = 0;
		red_level = strtoul(red_level_name, &end, 0);
		if (errno || *end || red_level > 7) {
			fprintf(stderr,
				"unknown RP1_HUB75_SEED_RED3_LEVEL=%s "
				"(use 0..7)\n",
				red_level_name);
			exit(2);
		}
		*rgb = (uint16_t)red_level;
		return 1;
	}

	if (!name || !strcmp(name, "pattern"))
		return 0;
	if (!strcmp(name, "black")) {
		*rgb = 0;
		return 1;
	}
	if (!strcmp(name, "red")) {
		*rgb = pack_rgb333(255, 0, 0);
		return 1;
	}
	if (!strcmp(name, "green")) {
		*rgb = pack_rgb333(0, 255, 0);
		return 1;
	}
	if (!strcmp(name, "blue")) {
		*rgb = pack_rgb333(0, 0, 255);
		return 1;
	}
	if (!strcmp(name, "white")) {
		*rgb = pack_rgb333(255, 255, 255);
		return 1;
	}
	if (!strcmp(name, "yellow")) {
		*rgb = pack_rgb333(255, 255, 0);
		return 1;
	}
	if (!strcmp(name, "cyan")) {
		*rgb = pack_rgb333(0, 255, 255);
		return 1;
	}
	if (!strcmp(name, "magenta")) {
		*rgb = pack_rgb333(255, 0, 255);
		return 1;
	}

	fprintf(stderr,
		"unknown RP1_HUB75_SEED_SOLID=%s "
		"(use pattern, black, red, green, blue, white, yellow, cyan, magenta)\n",
		name);
	exit(2);
}

static uint16_t pattern_rgb333(unsigned int col, unsigned int y,
			       unsigned int seq)
{
	uint8_t r;
	uint8_t g;
	uint8_t b;
	unsigned int dx = (col * 4U + seq * 5U) & 0xff;
	unsigned int dy = (y * 4U + seq * 3U) & 0xff;
	unsigned int ripple = (dx * dx + dy * dy) >> 7;
	uint8_t hue = (uint8_t)(col * 5U + y * 7U + seq * 4U + ripple +
				((col * 11U) ^ (y * 13U) ^ (seq * 9U)));
	uint8_t value = (uint8_t)(180U + (((unsigned int)tri8(col * 3U + y * 5U +
							       seq * 7U) * 75U) /
				      255U));

	hsv_to_rgb(hue, 255, value, &r, &g, &b);

	return pack_rgb333(r, g, b);
}

static void write_frame(uint32_t *dst, unsigned int seq, const char *solid_name)
{
	unsigned int row;
	unsigned int col;
	uint16_t solid = 0;
	int use_solid = solid_rgb333(solid_name, &solid);

	for (row = 0; row < ROWPAIRS; row++) {
		for (col = 0; col < COLS; col++) {
			uint16_t upper = use_solid ? solid :
					 pattern_rgb333(col, row, seq);
			uint16_t lower = use_solid ? solid :
					 pattern_rgb333(col, row + ROWPAIRS, seq);

			dst[row * COLS + col] = upper | ((uint32_t)lower << 16);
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
	for (slot = 0; slot < slot_count; slot++) {
		write_frame(frame, slot, solid_name);
		memcpy((void *)(base + offset + slot * slot_stride), frame,
		       ROWPLANE_BYTES);
		__sync_synchronize();
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("seeded-rgb333-words offset=0x%x slots=%u stride=%u rows=%u cols=%u bytes_per_slot=%zu solid=%s\n",
	       offset, slot_count, slot_stride, ROWPAIRS, COLS, ROWPLANE_BYTES,
	       solid_name ? solid_name : "pattern");
	return 0;
}
