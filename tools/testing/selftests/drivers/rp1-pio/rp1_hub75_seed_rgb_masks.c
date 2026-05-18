/*
 * Seed 32-bit RGB mask rows for the core1 direct-PROC_RIO HUB75 tests.
 */

#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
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

#define GPIO_R1		5
#define GPIO_G1		13
#define GPIO_B1		6
#define GPIO_R2		12
#define GPIO_G2		16
#define GPIO_B2		23

#define PIN(_gpio)	(1U << (_gpio))
#define PIN_R1		PIN(GPIO_R1)
#define PIN_G1		PIN(GPIO_G1)
#define PIN_B1		PIN(GPIO_B1)
#define PIN_R2		PIN(GPIO_R2)
#define PIN_G2		PIN(GPIO_G2)
#define PIN_B2		PIN(GPIO_B2)

static void write_row(uint32_t *dst, unsigned int row, unsigned int seq)
{
	unsigned int col;

	for (col = 0; col < COLS; col++) {
		unsigned int phase = (seq + row * 3 + col) & 7;
		uint32_t rgb = 0;

		if (phase & 1)
			rgb |= PIN_R1;
		if (phase & 2)
			rgb |= PIN_G1;
		if (phase & 4)
			rgb |= PIN_B1;
		if ((phase + row) & 1)
			rgb |= PIN_R2;
		if ((phase + row) & 2)
			rgb |= PIN_G2;
		if ((phase + row) & 4)
			rgb |= PIN_B2;

		dst[col] = rgb;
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
			write_row(rows + row * COLS, row, slot);
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("seeded-rgb-masks offset=0x%x slots=%u stride=%u rows=%u cols=%u bytes_per_slot=%zu\n",
	       offset, slot_count, slot_stride, ROWS, COLS, ROWPLANE_BYTES);
	return 0;
}
