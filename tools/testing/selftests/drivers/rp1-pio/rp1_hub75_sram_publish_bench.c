/*
 * HUB75 row-plane producer benchmark for RP1 shared SRAM.
 *
 * This measures the Linux->RP1 SRAM publication rate in the same unit the
 * direct-RIO worker consumes: one 32-row row-plane table.
 */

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
#define DEFAULT_SECONDS		3.0
#define DEFAULT_PWM_BITS	11
#define DEFAULT_PANELS		4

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

#define PIN(_gpio)	(1U << (_gpio))
#define BIT(_bit)	(1U << (_bit))
#define PIN_CLK		PIN(GPIO_CLK)
#define PIN_LAT		PIN(GPIO_LAT)
#define PIN_OE		PIN(GPIO_OE)
#define PIN_A		PIN(GPIO_A)
#define PIN_B		PIN(GPIO_B)
#define PIN_C		PIN(GPIO_C)
#define PIN_D		PIN(GPIO_D)
#define PIN_R1		PIN(GPIO_R1)
#define PIN_G1		PIN(GPIO_G1)
#define PIN_B1		PIN(GPIO_B1)
#define PIN_R2		PIN(GPIO_R2)
#define PIN_G2		PIN(GPIO_G2)
#define PIN_B2		PIN(GPIO_B2)
#define RGB_PINS	(PIN_R1 | PIN_G1 | PIN_B1 | PIN_R2 | PIN_G2 | PIN_B2)
#define BASE_WORD	PIN_OE

#define ROWS		32
#define WORDS_PER_ROW	68
#define ROWPLANE_WORDS	(ROWS * WORDS_PER_ROW)
#define ROWPLANE_BYTES	(ROWPLANE_WORDS * sizeof(uint32_t))
#define COLS		64
#define RGBMASK_WORDS	(ROWS * COLS)
#define RGBMASK_BYTES	(RGBMASK_WORDS * sizeof(uint32_t))
#define RGB6_BYTES	(ROWS * COLS)
#define NSEC_PER_SEC	1000000000ULL

enum stream_mode {
	MODE_RIO32,
	MODE_RGBMASK,
	MODE_STATE32,
	MODE_RGB6BYTE,
	MODE_RGB6PACKED,
};

static const uint32_t row_addr[ROWS] = {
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

static uint64_t nsec_now(void)
{
	struct timespec ts;

	if (clock_gettime(CLOCK_MONOTONIC_RAW, &ts)) {
		perror("clock_gettime");
		exit(1);
	}

	return (uint64_t)ts.tv_sec * NSEC_PER_SEC + ts.tv_nsec;
}

static void build_row(uint32_t *dst, uint32_t addr, uint32_t seq)
{
	for (unsigned int i = 0; i < 8; i++) {
		uint32_t phase = (seq + i) & 7;

		*dst++ = BASE_WORD | addr;
		*dst++ = BASE_WORD | addr | ((phase & 1) ? PIN_R1 : 0);
		*dst++ = BASE_WORD | addr | ((phase & 2) ? PIN_G1 : 0);
		*dst++ = BASE_WORD | addr | ((phase & 4) ? PIN_B1 : 0);
		*dst++ = BASE_WORD | addr | ((phase & 1) ? PIN_R2 : 0);
		*dst++ = BASE_WORD | addr | ((phase & 2) ? PIN_G2 : 0);
		*dst++ = BASE_WORD | addr | ((phase & 4) ? PIN_B2 : 0);
		*dst++ = BASE_WORD | addr | RGB_PINS;
	}

	*dst++ = BASE_WORD | addr | PIN_LAT;
	*dst++ = BASE_WORD | addr;
	*dst++ = addr;
	*dst++ = BASE_WORD | addr;
}

static void build_rowplane(uint32_t *buf, uint32_t seq)
{
	unsigned int words = 0;

	for (unsigned int row = 0; row < ROWS; row++) {
		build_row(buf + words, row_addr[row], seq + row);
		words += WORDS_PER_ROW;
	}
}

static uint32_t rgb_mask(unsigned int row, unsigned int col, uint32_t seq)
{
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

	return rgb;
}

static void build_rgbmask_rowplane(uint32_t *buf, uint32_t seq)
{
	for (unsigned int row = 0; row < ROWS; row++)
		for (unsigned int col = 0; col < COLS; col++)
			*buf++ = rgb_mask(row, col, seq);
}

static void build_state32_rowplane(uint32_t *buf, uint32_t seq)
{
	for (unsigned int row = 0; row < ROWS; row++)
		for (unsigned int col = 0; col < COLS; col++)
			*buf++ = BASE_WORD | row_addr[row] |
				 rgb_mask(row, col, seq);
}

static void build_rgb6byte_rowplane(uint32_t *buf, uint32_t seq,
				    unsigned int panels)
{
	uint8_t *bytes = (uint8_t *)buf;

	for (unsigned int row = 0; row < ROWS; row++) {
		for (unsigned int col = 0; col < COLS; col++) {
			for (unsigned int panel = 0; panel < panels; panel++) {
				uint32_t mask = rgb_mask(row, col,
							 seq + panel * 17);
				uint8_t rgb = 0;

				if (mask & PIN_R1)
					rgb |= BIT(0);
				if (mask & PIN_G1)
					rgb |= BIT(1);
				if (mask & PIN_B1)
					rgb |= BIT(2);
				if (mask & PIN_R2)
					rgb |= BIT(3);
				if (mask & PIN_G2)
					rgb |= BIT(4);
				if (mask & PIN_B2)
					rgb |= BIT(5);
				*bytes++ = rgb;
			}
		}
	}
}

static void build_rgb6packed_rowplane(uint32_t *buf, uint32_t seq,
				      unsigned int panels)
{
	uint32_t *words = buf;
	uint64_t acc = 0;
	unsigned int bits = 0;

	for (unsigned int row = 0; row < ROWS; row++) {
		for (unsigned int col = 0; col < COLS; col++) {
			for (unsigned int panel = 0; panel < panels; panel++) {
				uint32_t mask = rgb_mask(row, col,
							 seq + panel * 17);
				uint32_t rgb = 0;

				if (mask & PIN_R1)
					rgb |= BIT(0);
				if (mask & PIN_G1)
					rgb |= BIT(1);
				if (mask & PIN_B1)
					rgb |= BIT(2);
				if (mask & PIN_R2)
					rgb |= BIT(3);
				if (mask & PIN_G2)
					rgb |= BIT(4);
				if (mask & PIN_B2)
					rgb |= BIT(5);

				acc |= (uint64_t)rgb << bits;
				bits += 6;
				if (bits >= 32) {
					*words++ = (uint32_t)acc;
					acc >>= 32;
					bits -= 32;
				}
			}
		}
	}

	if (bits)
		*words++ = (uint32_t)acc;
}

static enum stream_mode parse_mode(const char *s)
{
	if (!s || !strcmp(s, "rio32"))
		return MODE_RIO32;
	if (!strcmp(s, "rgbmask"))
		return MODE_RGBMASK;
	if (!strcmp(s, "state32"))
		return MODE_STATE32;
	if (!strcmp(s, "rgb6byte"))
		return MODE_RGB6BYTE;
	if (!strcmp(s, "rgb6packed"))
		return MODE_RGB6PACKED;
	fprintf(stderr, "unknown mode: %s\n", s);
	exit(2);
}

static const char *mode_name(enum stream_mode mode)
{
	switch (mode) {
	case MODE_RIO32:
		return "rio32";
	case MODE_RGBMASK:
		return "rgbmask";
	case MODE_STATE32:
		return "state32";
	case MODE_RGB6BYTE:
		return "rgb6byte";
	case MODE_RGB6PACKED:
		return "rgb6packed";
	}
	return "unknown";
}

static size_t mode_bytes(enum stream_mode mode, unsigned int panels)
{
	switch (mode) {
	case MODE_RIO32:
		return ROWPLANE_BYTES;
	case MODE_RGBMASK:
	case MODE_STATE32:
		return RGBMASK_BYTES;
	case MODE_RGB6BYTE:
		return RGB6_BYTES * panels;
	case MODE_RGB6PACKED:
		return (ROWS * COLS * panels * 6 + 7) / 8;
	}
	return 0;
}

static void build_mode_rowplane(enum stream_mode mode, uint32_t *buf,
				uint32_t seq, unsigned int panels)
{
	switch (mode) {
	case MODE_RIO32:
		build_rowplane(buf, seq);
		break;
	case MODE_RGBMASK:
		build_rgbmask_rowplane(buf, seq);
		break;
	case MODE_STATE32:
		build_state32_rowplane(buf, seq);
		break;
	case MODE_RGB6BYTE:
		build_rgb6byte_rowplane(buf, seq, panels);
		break;
	case MODE_RGB6PACKED:
		build_rgb6packed_rowplane(buf, seq, panels);
		break;
	}
}

int main(int argc, char **argv)
{
	unsigned int offset = DEFAULT_OFFSET;
	double seconds = DEFAULT_SECONDS;
	unsigned int pwm_bits = DEFAULT_PWM_BITS;
	unsigned int panels = DEFAULT_PANELS;
	enum stream_mode mode = MODE_RIO32;
	size_t rowplane_bytes;
	size_t rowplane_words;
	volatile uint32_t *dst;
	uint32_t *rowplane;
	uint64_t start, now, deadline;
	uint64_t published = 0;
	double elapsed;
	void *map;
	int fd;

	if (argc > 1)
		offset = strtoul(argv[1], NULL, 0);
	if (argc > 2)
		seconds = strtod(argv[2], NULL);
	if (argc > 3)
		pwm_bits = strtoul(argv[3], NULL, 0);
	if (argc > 4)
		panels = strtoul(argv[4], NULL, 0);
	if (argc > 5)
		mode = parse_mode(argv[5]);
	rowplane_bytes = mode_bytes(mode, panels);
	rowplane_words = rowplane_bytes / sizeof(uint32_t);
	if (offset + rowplane_bytes > RP1_SRAM_MAP_SIZE || seconds <= 0.0 ||
	    !pwm_bits || !panels || rowplane_bytes % sizeof(uint32_t)) {
		fprintf(stderr, "usage: %s [offset] [seconds] [pwm_bits] [panels] [rio32|rgbmask|state32|rgb6byte|rgb6packed]\n",
			argv[0]);
		return 2;
	}

	rowplane = aligned_alloc(64, rowplane_bytes);
	if (!rowplane) {
		perror("aligned_alloc");
		return 1;
	}

	fd = open("/dev/mem", O_RDWR | O_SYNC);
	if (fd < 0) {
		perror("/dev/mem");
		free(rowplane);
		return 1;
	}

	map = mmap(NULL, RP1_SRAM_MAP_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED,
		   fd, RP1_SRAM_HOST_BASE);
	close(fd);
	if (map == MAP_FAILED) {
		perror("mmap");
		free(rowplane);
		return 1;
	}

	dst = (volatile uint32_t *)((volatile uint8_t *)map + offset);
	start = nsec_now();
	deadline = start + (uint64_t)(seconds * NSEC_PER_SEC);
	do {
		build_mode_rowplane(mode, rowplane, published, panels);
		for (unsigned int i = 0; i < rowplane_words; i++)
			dst[i] = rowplane[i];
		published++;
		now = nsec_now();
	} while (now < deadline);

	elapsed = (double)(now - start) / NSEC_PER_SEC;
	printf("mode=%s offset=0x%x rowplane_bytes=%zu rowplanes=%llu seconds=%.6f rowplanes_s=%.3f MiB_s=%.3f panel_fps=%.3f aggregate_hz=%.3f\n",
	       mode_name(mode), offset, rowplane_bytes,
	       (unsigned long long)published, elapsed,
	       (double)published / elapsed,
	       ((double)published * rowplane_bytes / (1024.0 * 1024.0)) / elapsed,
	       ((double)published / elapsed) / pwm_bits,
	       (((double)published / elapsed) / pwm_bits) * panels);

	munmap(map, RP1_SRAM_MAP_SIZE);
	free(rowplane);
	return 0;
}
