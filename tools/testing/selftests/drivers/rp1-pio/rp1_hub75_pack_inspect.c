/*
 * Inspect one packed /dev/rp1-hub75 STATE32 frame for the current 64x64
 * address map. This validates that row pair 16 carries the E address bit.
 */

#define _GNU_SOURCE

#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <asm-generic/ioctl.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

#include <misc/rp1_hub75_if.h>

#define DEFAULT_DEV	"/dev/" RP1H_DEVICE_NAME
#define COLS		64
#define ROWS		64
#define PWM_BITS	1
#define GPIO_OE		18
#define GPIO_E		24
#define PIN(_gpio)	(1U << (_gpio))

static uint32_t rgb333_word(uint8_t top_r, uint8_t top_g, uint8_t top_b,
			    uint8_t bottom_r, uint8_t bottom_g, uint8_t bottom_b)
{
	return (top_r >> 5) | ((top_g >> 5) << 3) | ((top_b >> 5) << 6) |
	       ((bottom_r >> 5) << 16) | ((bottom_g >> 5) << 19) |
	       ((bottom_b >> 5) << 22);
}

static int inspect_state32_e(int fd)
{
	struct rp1h_config cfg = {
		.size = sizeof(cfg),
		.cols = COLS,
		.rows = ROWS,
		.pwm_bits = PWM_BITS,
		.mapping = RP1H_MAPPING_ADAFRUIT_HAT_PWM,
		.format = RP1H_FORMAT_RGB888,
		.flags = RP1H_F_E_LINE_PRESENT,
		.stream_format = RP1H_STREAM_STATE32,
		.panel_count = 1,
		.lane_count = 1,
		.chain_length = 1,
	};
	struct rp1h_pack_frame pack = { .size = sizeof(pack) };
	struct rp1h_mmap_header *hdr;
	uint8_t *frame;
	uint32_t *words;
	uint32_t row0;
	uint32_t row16;
	void *map;
	int ret = 1;

	if (ioctl(fd, RP1H_CONFIG, &cfg)) {
		perror("RP1H_CONFIG state32");
		return 1;
	}

	frame = calloc(1, cfg.frame_bytes);
	if (!frame) {
		perror("calloc");
		return 1;
	}

	pack.length = cfg.frame_bytes;
	pack.data = (uintptr_t)frame;
	if (ioctl(fd, RP1H_PACK_FRAME, &pack)) {
		perror("RP1H_PACK_FRAME state32");
		goto out_free;
	}

	map = mmap(NULL, cfg.mmap_size, PROT_READ, MAP_SHARED, fd, 0);
	if (map == MAP_FAILED) {
		perror("mmap");
		goto out_free;
	}

	hdr = map;
	words = (uint32_t *)((uint8_t *)map + cfg.words_offset);
	row0 = words[0];
	row16 = words[16 * cfg.words_per_row_plane];

	printf("header pin_e=0x%08x addr_lines=%u row_pairs=%u words_per_row_plane=%u\n",
	       hdr->pin_e, hdr->addr_line_count, hdr->row_pairs,
	       hdr->words_per_row_plane);
	printf("row0=0x%08x row16=0x%08x expected_oe=0x%08x expected_e=0x%08x\n",
	       row0, row16, PIN(GPIO_OE), PIN(GPIO_E));

	if (hdr->pin_e != PIN(GPIO_E)) {
		fprintf(stderr, "FAIL: header pin_e is not GPIO24\n");
		goto out_munmap;
	}
	if (!(row0 & PIN(GPIO_OE)) || (row0 & PIN(GPIO_E))) {
		fprintf(stderr, "FAIL: row0 should have OE and no E\n");
		goto out_munmap;
	}
	if (!(row16 & PIN(GPIO_OE)) || !(row16 & PIN(GPIO_E))) {
		fprintf(stderr, "FAIL: row16 should have OE and E\n");
		goto out_munmap;
	}

	puts("rp1_hub75_pack_inspect=PASS");
	ret = 0;

out_munmap:
	munmap(map, cfg.mmap_size);
out_free:
	free(frame);
	return ret;
}

static int inspect_rgb333(int fd)
{
	struct rp1h_config cfg = {
		.size = sizeof(cfg),
		.cols = COLS,
		.rows = ROWS,
		.pwm_bits = 3,
		.mapping = RP1H_MAPPING_ADAFRUIT_HAT_PWM,
		.format = RP1H_FORMAT_RGB888,
		.stream_format = RP1H_STREAM_RGB333_WORD,
		.panel_count = 1,
		.lane_count = 1,
		.chain_length = 1,
	};
	struct rp1h_pack_frame pack = { .size = sizeof(pack) };
	struct rp1h_mmap_header *hdr;
	uint8_t *frame;
	uint32_t *words;
	uint32_t expected;
	int ret = 1;
	void *map;

	if (ioctl(fd, RP1H_CONFIG, &cfg)) {
		perror("RP1H_CONFIG rgb333");
		return 1;
	}

	frame = calloc(1, cfg.frame_bytes);
	if (!frame) {
		perror("calloc");
		return 1;
	}

	frame[0] = 0xff;
	frame[1] = 0x80;
	frame[2] = 0x00;
	frame[(ROWS / 2 * COLS) * 3 + 0] = 0x20;
	frame[(ROWS / 2 * COLS) * 3 + 1] = 0x60;
	frame[(ROWS / 2 * COLS) * 3 + 2] = 0xe0;

	pack.length = cfg.frame_bytes;
	pack.data = (uintptr_t)frame;
	if (ioctl(fd, RP1H_PACK_FRAME, &pack)) {
		perror("RP1H_PACK_FRAME rgb333");
		goto out_free;
	}

	map = mmap(NULL, cfg.mmap_size, PROT_READ, MAP_SHARED, fd, 0);
	if (map == MAP_FAILED) {
		perror("mmap");
		goto out_free;
	}

	hdr = map;
	words = (uint32_t *)((uint8_t *)map + cfg.words_offset);
	expected = rgb333_word(0xff, 0x80, 0x00, 0x20, 0x60, 0xe0);

	printf("rgb333 header words=%u bpp=%u planes=%u flags=0x%08x first=0x%08x expected=0x%08x\n",
	       hdr->words_per_frame, hdr->bits_per_pixel, hdr->plane_count,
	       hdr->flags, words[0], expected);

	if (hdr->stream_format != RP1H_STREAM_RGB333_WORD) {
		fprintf(stderr, "FAIL: rgb333 stream format not reflected in header\n");
		goto out_munmap;
	}
	if (hdr->words_per_frame != (ROWS / 2) * COLS ||
	    hdr->bits_per_pixel != 18 || hdr->plane_count != 3) {
		fprintf(stderr, "FAIL: rgb333 geometry metadata mismatch\n");
		goto out_munmap;
	}
	if (!(hdr->flags & RP1H_F_E_LINE_PRESENT) ||
	    hdr->pin_e != PIN(GPIO_E)) {
		fprintf(stderr, "FAIL: rgb333 64-row config should advertise E\n");
		goto out_munmap;
	}
	if (words[0] != expected) {
		fprintf(stderr, "FAIL: rgb333 packed word mismatch\n");
		goto out_munmap;
	}

	puts("rp1_hub75_pack_inspect_rgb333=PASS");
	ret = 0;

out_munmap:
	munmap(map, cfg.mmap_size);
out_free:
	free(frame);
	return ret;
}

int main(int argc, char **argv)
{
	const char *dev = argc > 1 ? argv[1] : DEFAULT_DEV;
	int ret = 1;
	int fd;

	fd = open(dev, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		perror(dev);
		return 1;
	}

	if (inspect_state32_e(fd))
		goto out_close;
	if (inspect_rgb333(fd))
		goto out_close;

	ret = 0;

out_close:
	close(fd);
	return ret;
}
