/*
 * Seed a fixed RP1 shared-SRAM row table for the core1 HUB75 benchmarks.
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
#define DEFAULT_SLOT_STRIDE	(32 * 68 * sizeof(uint32_t))

#define GPIO_CLK	17
#define GPIO_LAT	21
#define GPIO_OE		18
#define GPIO_A		22
#define GPIO_B		26
#define GPIO_C		27
#define GPIO_D		20
#define GPIO_R1		5
#define GPIO_G1		13
#define GPIO_B1		6
#define GPIO_R2		12
#define GPIO_G2		16
#define GPIO_B2		23

#define PIN_CLK		(1U << GPIO_CLK)
#define PIN_LAT		(1U << GPIO_LAT)
#define PIN_OE		(1U << GPIO_OE)
#define PIN_A		(1U << GPIO_A)
#define PIN_B		(1U << GPIO_B)
#define PIN_C		(1U << GPIO_C)
#define PIN_D		(1U << GPIO_D)
#define PIN_R1		(1U << GPIO_R1)
#define PIN_G1		(1U << GPIO_G1)
#define PIN_B1		(1U << GPIO_B1)
#define PIN_R2		(1U << GPIO_R2)
#define PIN_G2		(1U << GPIO_G2)
#define PIN_B2		(1U << GPIO_B2)
#define RGB_PINS	(PIN_R1 | PIN_G1 | PIN_B1 | PIN_R2 | PIN_G2 | PIN_B2)
#define BASE_WORD	PIN_OE

static const uint32_t row_addr[32] = {
	0, PIN_A, PIN_B, PIN_A | PIN_B,
	PIN_C, PIN_A | PIN_C, PIN_B | PIN_C, PIN_A | PIN_B | PIN_C,
	PIN_D, PIN_A | PIN_D, PIN_B | PIN_D, PIN_A | PIN_B | PIN_D,
	PIN_C | PIN_D, PIN_A | PIN_C | PIN_D,
	PIN_B | PIN_C | PIN_D, PIN_A | PIN_B | PIN_C | PIN_D,
	0, PIN_A, PIN_B, PIN_A | PIN_B,
	PIN_C, PIN_A | PIN_C, PIN_B | PIN_C, PIN_A | PIN_B | PIN_C,
	PIN_D, PIN_A | PIN_D, PIN_B | PIN_D, PIN_A | PIN_B | PIN_D,
	PIN_C | PIN_D, PIN_A | PIN_C | PIN_D,
	PIN_B | PIN_C | PIN_D, PIN_A | PIN_B | PIN_C | PIN_D,
};

static void write_row(volatile uint32_t *dst, uint32_t addr)
{
	unsigned int i;

	for (i = 0; i < 8; i++) {
		*dst++ = BASE_WORD | addr;
		*dst++ = BASE_WORD | addr | PIN_R1;
		*dst++ = BASE_WORD | addr | PIN_G1;
		*dst++ = BASE_WORD | addr | PIN_B1;
		*dst++ = BASE_WORD | addr | PIN_R2;
		*dst++ = BASE_WORD | addr | PIN_G2;
		*dst++ = BASE_WORD | addr | PIN_B2;
		*dst++ = BASE_WORD | addr | RGB_PINS;
	}

	*dst++ = BASE_WORD | addr | PIN_LAT;
	*dst++ = BASE_WORD | addr;
	*dst++ = addr;
	*dst++ = BASE_WORD | addr;
}

int main(int argc, char **argv)
{
	unsigned int offset = DEFAULT_OFFSET;
	unsigned int slot_count = DEFAULT_SLOT_COUNT;
	unsigned int slot_stride = DEFAULT_SLOT_STRIDE;
	volatile uint8_t *base;
	volatile uint32_t *rows;
	size_t words;
	int fd;
	void *map;
	unsigned int i;
	unsigned int slot;

	if (argc > 1)
		offset = strtoul(argv[1], NULL, 0);
	if (argc > 2)
		slot_count = strtoul(argv[2], NULL, 0);
	if (argc > 3)
		slot_stride = strtoul(argv[3], NULL, 0);
	if (!slot_count || slot_stride < DEFAULT_SLOT_STRIDE ||
	    offset >= RP1_SRAM_MAP_SIZE ||
	    offset + (slot_count - 1) * slot_stride + DEFAULT_SLOT_STRIDE >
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
		rows = (volatile uint32_t *)(base + offset + slot * slot_stride);
		words = 0;
		for (i = 0; i < 32; i++) {
			write_row(rows + words, row_addr[i]);
			words += 68;
		}
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	printf("seeded offset=0x%x slots=%u stride=%u rows=32 bytes_per_slot=%zu\n",
	       offset, slot_count, slot_stride, DEFAULT_SLOT_STRIDE);
	return 0;
}
