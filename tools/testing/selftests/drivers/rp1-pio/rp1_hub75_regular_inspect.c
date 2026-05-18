// SPDX-License-Identifier: GPL-2.0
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

#define DEFAULT_DEV "/dev/" RP1H_DEVICE_NAME
#define DEFAULT_MMAP_SIZE (376832U)
#define PIN(gpio) (1U << (gpio))

static void count_pin_words(const uint32_t *words, uint32_t word_count,
			    uint32_t pin, const char *name)
{
	uint32_t count = 0;
	uint32_t i;

	for (i = 0; i < word_count; i++) {
		if (words[i] & pin)
			count++;
	}

	printf("%s gpio_mask=0x%08x words_high=%u/%u\n",
	       name, pin, count, word_count);
}

static int inspect_slot_words(int fd, uint32_t mmap_size, uint32_t slot_index)
{
	struct rp1h_mmap_header *hdr;
	uint32_t *slot_words;
	uint8_t *map;
	size_t slot_offset;
	uint32_t first_slot;
	uint32_t last_slot;

	map = mmap(NULL, mmap_size, PROT_READ, MAP_SHARED, fd, 0);
	if (map == MAP_FAILED) {
		perror("mmap");
		return 1;
	}

	hdr = (struct rp1h_mmap_header *)map;
	printf("current header cols=%u rows=%u pwm=%u mapping=%u stream=%u panels=%u lanes=%u chains=%u\n",
	       hdr->cols, hdr->rows, hdr->pwm_bits, hdr->mapping, hdr->stream_format,
	       hdr->panel_count, hdr->lane_count, hdr->chain_length);
	printf("current words=%u words_per_row_plane=%u slots=%u slot_stride=%u producer=%u consumer=%u\n",
	       hdr->words_per_frame, hdr->words_per_row_plane, hdr->slot_count,
	       hdr->slot_stride_bytes, hdr->producer_head, hdr->consumer_tail);
	for (uint32_t slot = 0; slot < hdr->slot_count && slot < RP1H_MAX_SLOTS; slot++) {
		uint64_t slot_dma = ((uint64_t)hdr->slot_dma_addr_hi[slot] << 32) |
				    hdr->slot_dma_addr_lo[slot];

		printf("slot_dma[%u]=0x%016llx\n", slot,
		       (unsigned long long)slot_dma);
	}

	first_slot = slot_index >= hdr->slot_count ? 0 : slot_index;
	last_slot = slot_index >= hdr->slot_count ? hdr->slot_count : slot_index + 1;
	for (uint32_t slot = first_slot; slot < last_slot; slot++) {
		slot_offset = hdr->words_offset + (size_t)slot * hdr->slot_stride_bytes;
		slot_words = (uint32_t *)(map + slot_offset);
		printf("slot=%u first_words", slot);
		for (uint32_t i = 0; i < 8 && i < hdr->words_per_frame; i++)
			printf(" %08x", slot_words[i]);
		printf("\n");

		count_pin_words(slot_words, hdr->words_per_frame, PIN(27), "P0_G1");
		count_pin_words(slot_words, hdr->words_per_frame, PIN(9), "P0_G2");
		count_pin_words(slot_words, hdr->words_per_frame, PIN(5), "P1_G1");
		count_pin_words(slot_words, hdr->words_per_frame, PIN(13), "P1_G2");
		count_pin_words(slot_words, hdr->words_per_frame, PIN(12), "P1_R1");
		count_pin_words(slot_words, hdr->words_per_frame, PIN(19), "P1_R2");
	}

	if (munmap(map, mmap_size))
		perror("munmap");
	return 0;
}

int main(int argc, char **argv)
{
	int read_current = argc > 1 && !strcmp(argv[1], "--read-current");
	uint32_t current_mmap_size = argc > 2 ? strtoul(argv[2], NULL, 0) :
				    DEFAULT_MMAP_SIZE;
	const char *dev = argc > 1 && !read_current ? argv[1] : DEFAULT_DEV;
	struct rp1h_config cfg = {
		.size = sizeof(cfg),
		.cols = 64,
		.rows = 64,
		.pwm_bits = 8,
		.mapping = RP1H_MAPPING_REGULAR,
		.format = RP1H_FORMAT_RGB888,
		.flags = RP1H_F_E_LINE_PRESENT,
		.stream_format = RP1H_STREAM_STATE32,
		.panel_count = 4,
		.lane_count = 2,
		.chain_length = 2,
		.slot_count = 2,
		.dwell_shift_limit = RP1H_DEFAULT_DWELL_SHIFT_LIMIT,
	};
	struct rp1h_queue_frame queue = {
		.size = sizeof(queue),
		.flags = RP1H_QUEUE_F_NONBLOCK | RP1H_QUEUE_F_REPLACE_PENDING,
	};
	uint8_t *frame;
	int fd;
	int ret = 1;

	fd = open(dev, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		perror(dev);
		return 1;
	}

	if (read_current) {
		ret = inspect_slot_words(fd, current_mmap_size, UINT32_MAX);
		goto out_close;
	}

	if (ioctl(fd, RP1H_CONFIG, &cfg)) {
		perror("RP1H_CONFIG");
		goto out_close;
	}

	frame = calloc(1, cfg.frame_bytes);
	if (!frame) {
		perror("calloc");
		goto out_close;
	}
	for (uint32_t i = 0; i < cfg.frame_bytes; i += 3)
		frame[i + 1] = 0xff;

	queue.length = cfg.frame_bytes;
	queue.data = (uintptr_t)frame;
	if (ioctl(fd, RP1H_QUEUE_FRAME, &queue)) {
		perror("RP1H_QUEUE_FRAME");
		goto out_free;
	}

	printf("configured cols=%u rows=%u pwm=%u mapping=%u stream=%u panels=%u lanes=%u chains=%u\n",
	       cfg.cols, cfg.rows, cfg.pwm_bits, cfg.mapping, cfg.stream_format,
	       cfg.panel_count, cfg.lane_count, cfg.chain_length);
	printf("configured dwell_shift_limit=%u\n", cfg.dwell_shift_limit);
	printf("frame_bytes=%u words=%u words_per_row_plane=%u slots=%u slot_stride=%u queued_seq=%u slot=%u\n",
	       cfg.frame_bytes, cfg.words_per_frame, cfg.words_per_row_plane,
	       cfg.slot_count, cfg.slot_stride_bytes, queue.seq, queue.slot_index);
	inspect_slot_words(fd, cfg.mmap_size, queue.slot_index);
	ret = 0;

out_free:
	free(frame);
out_close:
	close(fd);
	return ret;
}
