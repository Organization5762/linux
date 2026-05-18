/*
 * Minimal concurrent ch0/ch1 RP1 DW AXI DMA memcpy benchmark.
 *
 * Source is the queued /dev/rp1-hub75 coherent slot DMA address. Destinations
 * are disjoint RP1 SRAM windows kept away from firmware shmem and scanner
 * control/status scratch.
 */

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <linux/ioctl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define RP1H_MAGIC 0x52314837U
#define RP1H_MAX_PWM_BITS 11
#define RP1H_MAX_SLOTS 2
#define RP1H_STREAM_STATE32 3U
#define RP1H_DEVICE_PATH "/dev/rp1-hub75"
#define DEFAULT_ITERATIONS 1000U
#define DEFAULT_BYTES 8192U
#define HZ_REFERENCE_BYTES 196608U

#define RP1H_IOC_MAGIC 'H'
#define RP1H_CONFIG _IOWR(RP1H_IOC_MAGIC, 0x40, struct rp1h_config)
#define RP1H_QUEUE_FRAME _IOWR(RP1H_IOC_MAGIC, 0x43, struct rp1h_queue_frame)

#define RP1_HOST_BASE 0x1f00000000ULL
#define RP1_SRAM_HOST_BASE 0x1f00400000ULL
#define RP1_SRAM_MAP_SIZE 0x10000U
#define RP1_SRAM_DMA_BASE 0xc020000000ULL
#define RP1_DMA_REG_OFF 0x188000U
#define RP1_DMA_HOST_BASE (RP1_HOST_BASE + RP1_DMA_REG_OFF)
#define RP1_DMA_MAP_SIZE 0x1000U

#define DST0_OFF 0x9000U
#define DST1_OFF 0xd000U
#define DST0_LIMIT 0xb000U
#define DST1_LIMIT 0xf000U

#define DMAC_CFG 0x010U
#define DMAC_CHEN 0x018U
#define DMAC_COMMON_INTCLEAR 0x038U
#define COMMON_REG_LEN 0x100U
#define CHAN_REG_LEN 0x100U
#define CH_SAR 0x000U
#define CH_DAR 0x008U
#define CH_BLOCK_TS 0x010U
#define CH_CTL_L 0x018U
#define CH_CTL_H 0x01cU
#define CH_CFG_L 0x020U
#define CH_CFG_H 0x024U
#define CH_LLP 0x028U
#define CH_INTSTATUS_ENA 0x080U
#define CH_INTSTATUS 0x088U
#define CH_INTSIGNAL_ENA 0x090U
#define CH_INTCLEAR 0x098U

#define DMAC_EN 1U
#define CH_CTL_H_ARLEN_EN (1U << 6)
#define CH_CTL_H_ARLEN_POS 7
#define CH_CTL_H_AWLEN_EN (1U << 15)
#define CH_CTL_H_AWLEN_POS 16
#define CH_CTL_L_DST_MSIZE_POS 18
#define CH_CTL_L_SRC_MSIZE_POS 14
#define CH_CTL_L_DST_WIDTH_POS 11
#define CH_CTL_L_SRC_WIDTH_POS 8
#define CH_CFG2_H_PRIORITY_POS 20
#define CH_CFG_H_HS_SEL_DST_POS 4
#define CH_CFG_H_HS_SEL_SRC_POS 3

#define IRQ_DMA_TRF (1U << 1)
#define IRQ_ALL_ERR ((0x3fU << 16) | (0x3ffU << 5))
#define IRQ_DONE_OR_ERR (IRQ_DMA_TRF | IRQ_ALL_ERR)

struct rp1h_config {
	uint32_t size;
	uint16_t cols;
	uint16_t rows;
	uint8_t pwm_bits;
	uint8_t mapping;
	uint8_t format;
	uint8_t reserved0;
	uint32_t flags;
	uint32_t frame_bytes;
	uint32_t mmap_size;
	uint32_t words_offset;
	uint32_t words_per_frame;
	uint32_t stream_format;
	uint32_t bits_per_pixel;
	uint32_t panel_count;
	uint32_t words_per_row_plane;
	uint32_t bytes_per_row_plane;
	uint32_t words_per_row_plane_aligned;
	uint32_t bytes_per_row_plane_aligned;
	uint32_t lane_count;
	uint32_t chain_length;
	uint32_t addr_line_count;
	uint32_t slot_count;
	uint32_t slot_stride_bytes;
	uint32_t reserved1[2];
};

struct rp1h_queue_frame {
	uint32_t size;
	uint32_t length;
	uint32_t flags;
	uint32_t slot_index;
	uint64_t data;
	uint32_t seq;
	uint32_t reserved0;
};

struct rp1h_mmap_header {
	uint32_t magic;
	uint16_t version;
	uint16_t header_size;
	uint16_t cols;
	uint16_t rows;
	uint8_t pwm_bits;
	uint8_t mapping;
	uint8_t format;
	uint8_t reserved0;
	uint32_t flags;
	uint32_t frame_seq;
	uint32_t words_offset;
	uint32_t words_per_frame;
	uint32_t pins[14];
	uint32_t dwell[RP1H_MAX_PWM_BITS];
	uint32_t stream_format;
	uint32_t bits_per_pixel;
	uint32_t row_pairs;
	uint32_t plane_count;
	uint32_t panel_count;
	uint32_t words_per_row_plane;
	uint32_t bytes_per_row_plane;
	uint32_t words_per_row_plane_aligned;
	uint32_t bytes_per_row_plane_aligned;
	uint32_t lane_count;
	uint32_t chain_length;
	uint32_t addr_line_count;
	uint32_t slot_count;
	uint32_t slot_stride_bytes;
	uint32_t producer_head;
	uint32_t consumer_tail;
	uint32_t buffer_dma_addr_lo;
	uint32_t buffer_dma_addr_hi;
	uint32_t slot_dma_addr_lo[RP1H_MAX_SLOTS];
	uint32_t slot_dma_addr_hi[RP1H_MAX_SLOTS];
};

static uint32_t read32(volatile void *base, uint32_t off)
{
	return *(volatile uint32_t *)((volatile uint8_t *)base + off);
}

static void write32(volatile void *base, uint32_t off, uint32_t value)
{
	*(volatile uint32_t *)((volatile uint8_t *)base + off) = value;
}

static void write64(volatile void *base, uint32_t off, uint64_t value)
{
	write32(base, off, (uint32_t)value);
	write32(base, off + 4, (uint32_t)(value >> 32));
}

static double monotonic_seconds(void)
{
	struct timespec ts;

	if (clock_gettime(CLOCK_MONOTONIC, &ts)) {
		perror("clock_gettime");
		exit(1);
	}
	return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}

static void program_channel(volatile uint8_t *ch, uint64_t src, uint64_t dst,
			    uint32_t bytes, uint32_t priority, uint32_t burst_len)
{
	uint32_t ctl_lo = (1U << CH_CTL_L_DST_MSIZE_POS) |
			  (1U << CH_CTL_L_SRC_MSIZE_POS) |
			  (2U << CH_CTL_L_DST_WIDTH_POS) |
			  (2U << CH_CTL_L_SRC_WIDTH_POS);
	uint32_t ctl_hi = CH_CTL_H_ARLEN_EN |
			  ((burst_len - 1U) << CH_CTL_H_ARLEN_POS) |
			  CH_CTL_H_AWLEN_EN |
			  ((burst_len - 1U) << CH_CTL_H_AWLEN_POS);
	uint32_t cfg_hi = (priority << CH_CFG2_H_PRIORITY_POS) |
			  (1U << CH_CFG_H_HS_SEL_DST_POS) |
			  (1U << CH_CFG_H_HS_SEL_SRC_POS);

	write32(ch, CH_INTCLEAR, 0xffffffffU);
	write32(ch, CH_INTSTATUS_ENA, IRQ_DONE_OR_ERR);
	write32(ch, CH_INTSIGNAL_ENA, 0);
	write64(ch, CH_SAR, src);
	write64(ch, CH_DAR, dst);
	write32(ch, CH_BLOCK_TS, bytes / 4U - 1U);
	write32(ch, CH_BLOCK_TS + 4, 0);
	write32(ch, CH_CTL_L, ctl_lo);
	write32(ch, CH_CTL_H, ctl_hi);
	write32(ch, CH_CFG_L, 0);
	write32(ch, CH_CFG_H, cfg_hi);
	write64(ch, CH_LLP, 0);
}

static unsigned int verify_bytes(volatile uint8_t *got, uint8_t *expected,
				 uint32_t bytes)
{
	unsigned int bad = 0;

	for (uint32_t i = 0; i < bytes; i++) {
		if (got[i] == expected[i])
			continue;
		if (bad < 8)
			printf("mismatch off=%u got=0x%02x expected=0x%02x\n",
			       i, got[i], expected[i]);
		bad++;
	}
	return bad;
}

int main(int argc, char **argv)
{
	uint32_t bytes = argc > 1 ? (uint32_t)strtoul(argv[1], NULL, 0) :
			 DEFAULT_BYTES;
	uint32_t iterations = argc > 2 ? (uint32_t)strtoul(argv[2], NULL, 0) :
			     DEFAULT_ITERATIONS;
	uint32_t burst_len = argc > 3 ? (uint32_t)strtoul(argv[3], NULL, 0) : 8U;
	struct rp1h_config cfg = {
		.size = sizeof(cfg),
		.cols = 256,
		.rows = 64,
		.pwm_bits = 6,
		.stream_format = RP1H_STREAM_STATE32,
		.panel_count = 1,
		.chain_length = 1,
		.slot_count = RP1H_MAX_SLOTS,
	};
	struct rp1h_queue_frame queue = {
		.size = sizeof(queue),
	};
	struct rp1h_mmap_header *hdr;
	volatile uint8_t *dma;
	volatile uint8_t *ch0;
	volatile uint8_t *ch1;
	volatile uint8_t *dst0;
	volatile uint8_t *dst1;
	uint64_t slot_dma;
	uint32_t status0 = 0;
	uint32_t status1 = 0;
	uint32_t mmap_size;
	double start;
	double elapsed;
	void *hub_map;
	void *dma_map;
	void *sram_map;
	uint8_t *frame;
	uint8_t *expected;
	int dev_fd;
	int mem_fd;
	unsigned int bad0;
	unsigned int bad1;
	unsigned int timeouts = 0;
	unsigned int dma_errors = 0;

	if (!bytes || bytes & 3 || bytes > DEFAULT_BYTES || !iterations ||
	    !burst_len || burst_len > 256U || (burst_len & (burst_len - 1U))) {
		fprintf(stderr, "usage: %s [bytes<=8192] [iterations] [burst_len]\n",
			argv[0]);
		return 2;
	}
	if (DST0_OFF + bytes > DST0_LIMIT || DST1_OFF + bytes > DST1_LIMIT) {
		fprintf(stderr, "unsafe fixed dual SRAM layout for bytes=%u\n", bytes);
		return 2;
	}

	dev_fd = open(RP1H_DEVICE_PATH, O_RDWR | O_CLOEXEC);
	if (dev_fd < 0) {
		perror(RP1H_DEVICE_PATH);
		return 1;
	}
	if (ioctl(dev_fd, RP1H_CONFIG, &cfg)) {
		perror("RP1H_CONFIG");
		return 1;
	}
	frame = malloc(cfg.frame_bytes);
	expected = malloc(bytes);
	if (!frame || !expected) {
		perror("malloc");
		return 1;
	}
	for (uint32_t i = 0; i < cfg.frame_bytes; i++)
		frame[i] = (uint8_t)(i * 29U + 17U);
	queue.length = cfg.frame_bytes;
	queue.data = (uint64_t)(uintptr_t)frame;
	if (ioctl(dev_fd, RP1H_QUEUE_FRAME, &queue)) {
		perror("RP1H_QUEUE_FRAME");
		return 1;
	}

	mmap_size = cfg.mmap_size;
	hub_map = mmap(NULL, mmap_size, PROT_READ | PROT_WRITE, MAP_SHARED,
		       dev_fd, 0);
	if (hub_map == MAP_FAILED) {
		perror("mmap hub75");
		return 1;
	}
	hdr = hub_map;
	if (hdr->magic != RP1H_MAGIC || queue.slot_index >= hdr->slot_count) {
		fprintf(stderr, "bad header magic=0x%08x slot=%u count=%u\n",
			hdr->magic, queue.slot_index, hdr->slot_count);
		return 1;
	}
	slot_dma = ((uint64_t)hdr->slot_dma_addr_hi[queue.slot_index] << 32) |
		   hdr->slot_dma_addr_lo[queue.slot_index];
	if (!slot_dma || !(slot_dma >> 32)) {
		fprintf(stderr, "refusing low slot_dma=0x%016" PRIx64 "\n",
			slot_dma);
		return 1;
	}

	mem_fd = open("/dev/mem", O_RDWR | O_SYNC | O_CLOEXEC);
	if (mem_fd < 0) {
		perror("/dev/mem");
		return 1;
	}
	dma_map = mmap(NULL, RP1_DMA_MAP_SIZE, PROT_READ | PROT_WRITE,
		       MAP_SHARED, mem_fd, RP1_DMA_HOST_BASE);
	sram_map = mmap(NULL, RP1_SRAM_MAP_SIZE, PROT_READ | PROT_WRITE,
			MAP_SHARED, mem_fd, RP1_SRAM_HOST_BASE);
	close(mem_fd);
	if (dma_map == MAP_FAILED || sram_map == MAP_FAILED) {
		perror("mmap rp1");
		return 1;
	}

	memcpy(expected, (uint8_t *)hub_map + hdr->words_offset +
	       queue.slot_index * hdr->slot_stride_bytes, bytes);
	dst0 = (volatile uint8_t *)sram_map + DST0_OFF;
	dst1 = (volatile uint8_t *)sram_map + DST1_OFF;
	for (uint32_t i = 0; i < bytes; i += sizeof(uint32_t)) {
		write32((void *)dst0, i, 0);
		write32((void *)dst1, i, 0);
	}

	dma = dma_map;
	ch0 = dma + COMMON_REG_LEN;
	ch1 = dma + COMMON_REG_LEN + CHAN_REG_LEN;
	write32(dma, DMAC_CFG, DMAC_EN);
	write32(dma, DMAC_CHEN, (1U << 8) | (1U << 9));
	write32(dma, DMAC_COMMON_INTCLEAR, 0xffffffffU);
	start = monotonic_seconds();
	for (uint32_t iter = 0; iter < iterations; iter++) {
		double deadline;

		program_channel(ch0, slot_dma, RP1_SRAM_DMA_BASE + DST0_OFF,
				bytes, 0, burst_len);
		program_channel(ch1, slot_dma, RP1_SRAM_DMA_BASE + DST1_OFF,
				bytes, 1, burst_len);
		__sync_synchronize();
		write32(dma, DMAC_CHEN, (1U << 0) | (1U << 1) |
				  (1U << 8) | (1U << 9));

		deadline = monotonic_seconds() + 0.25;
		status0 = status1 = 0;
		while (monotonic_seconds() < deadline) {
			status0 = read32(ch0, CH_INTSTATUS);
			status1 = read32(ch1, CH_INTSTATUS);
			if ((status0 & IRQ_DONE_OR_ERR) &&
			    (status1 & IRQ_DONE_OR_ERR))
				break;
		}
		if (!(status0 & IRQ_DONE_OR_ERR) || !(status1 & IRQ_DONE_OR_ERR)) {
			timeouts++;
			break;
		}
		if ((status0 | status1) & IRQ_ALL_ERR)
			dma_errors++;
		write32(dma, DMAC_CHEN, (1U << 8) | (1U << 9));
		write32(ch0, CH_INTCLEAR, 0xffffffffU);
		write32(ch1, CH_INTCLEAR, 0xffffffffU);
	}
	elapsed = monotonic_seconds() - start;

	bad0 = verify_bytes(dst0, expected, bytes);
	bad1 = verify_bytes(dst1, expected, bytes);
	printf("rp1_dma_dual_memcpy_probe bytes_per_channel=%u iterations=%u "
	       "slot_dma=0x%016" PRIx64 " dst0=0x%llx dst1=0x%llx "
	       "status0=0x%08x status1=0x%08x bad0=%u bad1=%u\n",
	       bytes, iterations, slot_dma,
	       (unsigned long long)(RP1_SRAM_DMA_BASE + DST0_OFF),
	       (unsigned long long)(RP1_SRAM_DMA_BASE + DST1_OFF),
	       status0, status1, bad0, bad1);
	printf("rp1_dma_dual_memcpy_bench aggregate_bytes=%u iterations=%u "
	       "elapsed_sec=%.6f MBps=%.3f MiBps=%.3f equivalent_hz_%uB=%.3f "
	       "verified=%s timeouts=%u dma_errors=%u burst_len=%u cfg2_priority=yes\n",
	       bytes * 2U, iterations, elapsed,
	       ((double)bytes * 2.0 * (double)iterations / 1000000.0) / elapsed,
	       ((double)bytes * 2.0 * (double)iterations / (1024.0 * 1024.0)) / elapsed,
	       HZ_REFERENCE_BYTES,
	       (((double)bytes * 2.0 * (double)iterations) / elapsed) /
		       (double)HZ_REFERENCE_BYTES,
	       (bad0 || bad1) ? "no" : "yes", timeouts, dma_errors, burst_len);

	write32(dma, DMAC_CHEN, (1U << 8) | (1U << 9));
	write32(ch0, CH_INTCLEAR, 0xffffffffU);
	write32(ch1, CH_INTCLEAR, 0xffffffffU);
	munmap(sram_map, RP1_SRAM_MAP_SIZE);
	munmap(dma_map, RP1_DMA_MAP_SIZE);
	munmap(hub_map, mmap_size);
	free(expected);
	free(frame);
	close(dev_fd);
	return bad0 || bad1 || timeouts || dma_errors ||
	       !(status0 & IRQ_DMA_TRF) || !(status1 & IRQ_DMA_TRF) ? 1 : 0;
}
