/*
 * Minimal RP1 DW AXI DMA memcpy probe/benchmark for HUB75 slab-cache work.
 *
 * This deliberately bypasses Linux DMAengine and programs one RP1 DMA channel
 * directly. Source is a dma_alloc_coherent() slot exposed by /dev/rp1-hub75;
 * destination and the LLI live in RP1 shared SRAM.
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
#define HZ_REFERENCE_BYTES 196608U
#define SAFE_SRAM_DST_MIN 0x9000U
#define SAFE_SRAM_DST_MAX 0xf000U

#define RP1H_IOC_MAGIC 'H'
#define RP1H_CONFIG _IOWR(RP1H_IOC_MAGIC, 0x40, struct rp1h_config)
#define RP1H_QUEUE_FRAME _IOWR(RP1H_IOC_MAGIC, 0x43, struct rp1h_queue_frame)

#define RP1_HOST_BASE 0x1f00000000ULL
#define RP1_SRAM_HOST_BASE 0x1f00400000ULL
#define RP1_SRAM_MAP_SIZE 0x10000U
#define RP1_SRAM_DMA_BASE 0xc020000000ULL
#define RP1_FW_SHMEM_ADDR 0xff00U
#define RP1_DMA_REG_OFF 0x188000U
#define RP1_DMA_HOST_BASE (RP1_HOST_BASE + RP1_DMA_REG_OFF)
#define RP1_DMA_MAP_SIZE 0x1000U

#define DMAC_CFG 0x010U
#define DMAC_CHEN 0x018U
#define DMAC_COMMON_INTCLEAR 0x038U
#define DMAC_RESET 0x058U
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
#define CH_CTL_H_LLI_LAST (1U << 30)
#define CH_CTL_H_LLI_VALID (1U << 31)
#define CH_CTL_L_LAST_WRITE_EN (1U << 30)
#define CH_CTL_L_DST_MSIZE_POS 18
#define CH_CTL_L_SRC_MSIZE_POS 14
#define CH_CTL_L_DST_WIDTH_POS 11
#define CH_CTL_L_SRC_WIDTH_POS 8
#define CH_CFG_H_PRIORITY_POS 17
#define CH_CFG_H_HS_SEL_DST_POS 4
#define CH_CFG_H_HS_SEL_SRC_POS 3
#define CH_CFG_H_TT_FC_MEM_TO_MEM_DMAC 0

#define IRQ_BLOCK_TRF (1U << 0)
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

struct __attribute__((packed)) axi_dma_lli {
	uint64_t sar;
	uint64_t dar;
	uint32_t block_ts_lo;
	uint32_t block_ts_hi;
	uint64_t llp;
	uint32_t ctl_lo;
	uint32_t ctl_hi;
	uint32_t sstat;
	uint32_t dstat;
	uint32_t status_lo;
	uint32_t status_hi;
	uint32_t reserved_lo;
	uint32_t reserved_hi;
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

int main(int argc, char **argv)
{
	const uint32_t channel = argc > 1 ? (uint32_t)strtoul(argv[1], NULL, 0) : 7U;
	const uint32_t bytes = argc > 2 ? (uint32_t)strtoul(argv[2], NULL, 0) : 4096U;
	const uint32_t dst_off = argc > 3 ? (uint32_t)strtoul(argv[3], NULL, 0) : 0xe000U;
	const uint32_t lli_off = argc > 4 ? (uint32_t)strtoul(argv[4], NULL, 0) : 0xd000U;
	const uint64_t dst_dma_base_arg = argc > 5 ? strtoull(argv[5], NULL, 0) :
				      RP1_SRAM_DMA_BASE;
	const uint32_t iterations = argc > 6 ? (uint32_t)strtoul(argv[6], NULL, 0) :
				     DEFAULT_ITERATIONS;
	const int hot_reuse = argc > 7 && !strcmp(argv[7], "hot");
	const uint32_t burst_len = argc > 8 ? (uint32_t)strtoul(argv[8], NULL, 0) :
				   8U;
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
	volatile uint8_t *slot0;
	volatile uint8_t *dst_read;
	volatile uint8_t *dst;
	volatile uint8_t *dma;
	volatile uint8_t *ch;
	uint64_t slot_dma;
	uint64_t dst_dma_base;
	uint64_t lli_dma;
	uint64_t dst_dma;
	uint32_t mmap_size;
	uint32_t status = 0;
	uint32_t ctl_lo;
	uint32_t ctl_hi;
	uint32_t cfg_lo = 0;
	uint32_t cfg_hi;
	double deadline;
	double elapsed;
	double start;
	void *hub_map;
	void *dma_map;
	void *sram_map;
	uint8_t *frame;
	uint8_t *expected;
	int dev_fd;
	int mem_fd;
	unsigned int bad = 0;
	unsigned int timeouts = 0;
	unsigned int dma_errors = 0;

	if (channel >= 8 || !bytes || bytes > 32768 || bytes & 3 ||
	    dst_off + bytes > RP1_SRAM_MAP_SIZE ||
	    lli_off + sizeof(struct axi_dma_lli) > RP1_SRAM_MAP_SIZE ||
	    !iterations || !burst_len || burst_len > 256U ||
	    (burst_len & (burst_len - 1U))) {
		fprintf(stderr,
			"usage: %s [channel 0..7] [bytes<=32768 multiple-of-4] [dst_off] [lli_off] [dst_dma_base] [iterations] [hot] [burst_len power-of-two <=256]\n",
			argv[0]);
		return 2;
	}
	if (dst_dma_base_arg != UINT64_MAX &&
	    (dst_off < SAFE_SRAM_DST_MIN || dst_off + bytes > SAFE_SRAM_DST_MAX ||
	     lli_off < SAFE_SRAM_DST_MAX ||
	     lli_off + sizeof(struct axi_dma_lli) > RP1_FW_SHMEM_ADDR)) {
		fprintf(stderr,
			"unsafe SRAM layout: dst 0x%x..0x%x must stay within 0x%x..0x%x, "
			"and lli 0x%x must stay after destination and below 0xff00\n",
			dst_off, dst_off + bytes - 1U, SAFE_SRAM_DST_MIN,
			SAFE_SRAM_DST_MAX - 1U, lli_off);
		return 2;
	}

	dev_fd = open(RP1H_DEVICE_PATH, O_RDWR | O_CLOEXEC);
	if (dev_fd < 0) {
		perror(RP1H_DEVICE_PATH);
		return 1;
	}
	if (ioctl(dev_fd, RP1H_CONFIG, &cfg)) {
		perror("RP1H_CONFIG");
		close(dev_fd);
		return 1;
	}
	frame = calloc(1, cfg.frame_bytes);
	if (!frame) {
		perror("calloc frame");
		close(dev_fd);
		return 1;
	}
	for (uint32_t i = 0; i < cfg.frame_bytes; i += 3) {
		frame[i] = 255;
		frame[i + 1] = (uint8_t)(i >> 3);
		frame[i + 2] = (uint8_t)(255U - (i >> 4));
	}
	queue.length = cfg.frame_bytes;
	queue.data = (uint64_t)(uintptr_t)frame;
	if (ioctl(dev_fd, RP1H_QUEUE_FRAME, &queue)) {
		perror("RP1H_QUEUE_FRAME");
		free(frame);
		close(dev_fd);
		return 1;
	}
	printf("configured mmap_size=%u\n", cfg.mmap_size);
	fflush(stdout);
	mmap_size = cfg.mmap_size;
	hub_map = mmap(NULL, mmap_size, PROT_READ | PROT_WRITE, MAP_SHARED,
		       dev_fd, 0);
	if (hub_map == MAP_FAILED) {
		perror("mmap hub75");
		close(dev_fd);
		return 1;
	}
	hdr = hub_map;
	if (hdr->magic != RP1H_MAGIC) {
		fprintf(stderr, "bad header magic=0x%08x\n", hdr->magic);
		return 1;
	}
	printf("header words_offset=%u slot_stride=%u slot_dma0=0x%08x%08x\n",
	       hdr->words_offset, hdr->slot_stride_bytes,
	       hdr->slot_dma_addr_hi[0], hdr->slot_dma_addr_lo[0]);
	fflush(stdout);

	mem_fd = open("/dev/mem", O_RDWR | O_SYNC | O_CLOEXEC);
	if (mem_fd < 0) {
		perror("/dev/mem");
		return 1;
	}
	dma_map = mmap(NULL, RP1_DMA_MAP_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED,
		       mem_fd, RP1_DMA_HOST_BASE);
	sram_map = mmap(NULL, RP1_SRAM_MAP_SIZE, PROT_READ | PROT_WRITE,
			MAP_SHARED, mem_fd, RP1_SRAM_HOST_BASE);
	close(mem_fd);
	if (dma_map == MAP_FAILED) {
		perror("mmap rp1 dma");
		return 1;
	}
	if (sram_map == MAP_FAILED) {
		perror("mmap rp1 sram");
		return 1;
	}
	printf("mapped dma and sram\n");
	fflush(stdout);

	slot_dma = ((uint64_t)hdr->slot_dma_addr_hi[0] << 32) |
		   hdr->slot_dma_addr_lo[0];
	if (queue.slot_index >= hdr->slot_count) {
		fprintf(stderr, "bad queued slot_index=%u\n", queue.slot_index);
		return 1;
	}
	slot_dma = ((uint64_t)hdr->slot_dma_addr_hi[queue.slot_index] << 32) |
		   hdr->slot_dma_addr_lo[queue.slot_index];
	if (!slot_dma || !(slot_dma >> 32)) {
		fprintf(stderr,
			"refusing CPU/low-address fallback: queued slot_dma=0x%016" PRIx64 "\n",
			slot_dma);
		return 1;
	}
	dst = (volatile uint8_t *)sram_map + dst_off;
	if (dst_dma_base_arg == UINT64_MAX) {
		uint32_t dst_slot = queue.slot_index ^ 1U;

		dst_dma_base = ((uint64_t)hdr->slot_dma_addr_hi[dst_slot] << 32) |
			       hdr->slot_dma_addr_lo[dst_slot];
		dst_dma = dst_dma_base + dst_off;
		dst_read = (volatile uint8_t *)hub_map + hdr->words_offset +
			   dst_slot * hdr->slot_stride_bytes + dst_off;
	} else {
		dst_dma_base = dst_dma_base_arg;
		dst_dma = dst_dma_base + dst_off;
		dst_read = dst;
	}
	lli_dma = RP1_SRAM_DMA_BASE + lli_off;
	slot0 = (volatile uint8_t *)hub_map + hdr->words_offset +
		queue.slot_index * hdr->slot_stride_bytes;
	dma = dma_map;
	ch = dma + COMMON_REG_LEN + channel * CHAN_REG_LEN;

	expected = malloc(bytes);
	if (!expected) {
		perror("malloc expected");
		return 1;
	}
	memcpy(expected, (const void *)slot0, bytes);
	printf("clearing destination test buffer queued_slot=%u seq=%u\n",
	       queue.slot_index, queue.seq);
	fflush(stdout);
	if (dst_dma_base_arg != UINT64_MAX) {
		for (uint32_t i = 0; i < bytes; i += sizeof(uint32_t))
			write32((void *)dst, i, 0);
	}
	printf("destination cleared\n");
	fflush(stdout);
	for (uint32_t i = 0; i < sizeof(struct axi_dma_lli); i += sizeof(uint32_t))
		write32(sram_map, lli_off + i, 0);
	printf("lli cleared\n");
	fflush(stdout);

	ctl_lo = (1U << CH_CTL_L_DST_MSIZE_POS) |
		 (1U << CH_CTL_L_SRC_MSIZE_POS) |
		 (2U << CH_CTL_L_DST_WIDTH_POS) |
		 (2U << CH_CTL_L_SRC_WIDTH_POS) |
		 CH_CTL_L_LAST_WRITE_EN;
	ctl_hi = CH_CTL_H_ARLEN_EN | ((burst_len - 1U) << CH_CTL_H_ARLEN_POS) |
		 CH_CTL_H_AWLEN_EN | ((burst_len - 1U) << CH_CTL_H_AWLEN_POS);
	__sync_synchronize();
	printf("programming dma iterations=%u mode=%s burst_len=%u\n",
	       iterations, hot_reuse ? "hot" : "full", burst_len);
	fflush(stdout);

	cfg_hi = (7U << CH_CFG_H_PRIORITY_POS) |
		 (1U << CH_CFG_H_HS_SEL_DST_POS) |
		 (1U << CH_CFG_H_HS_SEL_SRC_POS) |
		 CH_CFG_H_TT_FC_MEM_TO_MEM_DMAC;
	if (hot_reuse) {
		write32(dma, DMAC_CFG, DMAC_EN);
		write32(dma, DMAC_CHEN, (1U << (channel + 8U)));
		write32(dma, DMAC_COMMON_INTCLEAR, 0xffffffffU);
		write32(ch, CH_INTCLEAR, 0xffffffffU);
		write32(ch, CH_INTSTATUS_ENA, IRQ_DONE_OR_ERR);
		write32(ch, CH_INTSIGNAL_ENA, 0);
		write32(ch, CH_CTL_L, ctl_lo);
		write32(ch, CH_CTL_H, ctl_hi);
		write32(ch, CH_CFG_L, 0);
		write32(ch, CH_CFG_H, cfg_hi);
		cfg_lo = read32(ch, CH_CFG_L);
		write64(ch, CH_LLP, 0);
		__sync_synchronize();
	}
	start = monotonic_seconds();
	for (uint32_t iter = 0; iter < iterations; iter++) {
		if (!hot_reuse) {
			write32(dma, DMAC_CFG, DMAC_EN);
			write32(dma, DMAC_CHEN, (1U << (channel + 8U)));
			write32(dma, DMAC_COMMON_INTCLEAR, 0xffffffffU);
			write32(ch, CH_INTCLEAR, 0xffffffffU);
			write32(ch, CH_INTSTATUS_ENA, IRQ_DONE_OR_ERR);
			write32(ch, CH_INTSIGNAL_ENA, 0);
		} else {
			write32(ch, CH_INTCLEAR, 0xffffffffU);
		}
		write64(ch, CH_SAR, slot_dma);
		write64(ch, CH_DAR, dst_dma);
		write32(ch, CH_BLOCK_TS, bytes / 4U - 1U);
		write32(ch, CH_BLOCK_TS + 4, 0);
		if (!hot_reuse) {
			write32(ch, CH_CTL_L, ctl_lo);
			write32(ch, CH_CTL_H, ctl_hi);
			write32(ch, CH_CFG_L, 0);
			write32(ch, CH_CFG_H, cfg_hi);
			cfg_lo = read32(ch, CH_CFG_L);
			write64(ch, CH_LLP, 0);
		}
		__sync_synchronize();
		write32(dma, DMAC_CHEN, (1U << channel) | (1U << (channel + 8U)));

		deadline = monotonic_seconds() + 0.25;
		status = 0;
		while (monotonic_seconds() < deadline) {
			status = read32(ch, CH_INTSTATUS);
			if (status & IRQ_DONE_OR_ERR)
				break;
		}
		if (!(status & IRQ_DONE_OR_ERR)) {
			timeouts++;
			break;
		}
		if (status & IRQ_ALL_ERR)
			dma_errors++;
		if (!hot_reuse)
			write32(dma, DMAC_CHEN, (1U << (channel + 8U)));
		write32(ch, CH_INTCLEAR, 0xffffffffU);
	}
	elapsed = monotonic_seconds() - start;

	for (uint32_t i = 0; i < bytes; i++) {
		uint8_t got = dst_read[i];
		uint8_t want = expected[i];

		if (got != want) {
			if (bad < 8)
				printf("mismatch off=%u got=0x%02x expected=0x%02x\n",
				       i, got, want);
			bad++;
		}
	}

	printf("rp1_dma_memcpy_probe channel=%u bytes=%u slot_dma=0x%016" PRIx64
	       " dst_dma=0x%016" PRIx64 " lli_dma=0x%016" PRIx64
	       " status=0x%08x cfg_l=0x%08x cfg_h=0x%08x chen=0x%08x bad=%u\n",
	       channel, bytes, slot_dma, dst_dma, lli_dma, status, cfg_lo,
	       cfg_hi, read32(dma, DMAC_CHEN), bad);
	printf("rp1_dma_memcpy_bench bytes=%u iterations=%u elapsed_sec=%.6f "
	       "MBps=%.3f MiBps=%.3f equivalent_hz_%uB=%.3f verified=%s "
	       "timeouts=%u dma_errors=%u\n",
	       bytes, iterations, elapsed,
	       ((double)bytes * (double)iterations / 1000000.0) / elapsed,
	       ((double)bytes * (double)iterations / (1024.0 * 1024.0)) / elapsed,
	       HZ_REFERENCE_BYTES,
	       (((double)bytes * (double)iterations) / elapsed) /
		       (double)HZ_REFERENCE_BYTES,
	       bad ? "no" : "yes", timeouts, dma_errors);

	write32(dma, DMAC_CHEN, (1U << (channel + 8U)));
	write32(ch, CH_INTCLEAR, 0xffffffffU);
	munmap(sram_map, RP1_SRAM_MAP_SIZE);
	munmap(dma_map, RP1_DMA_MAP_SIZE);
	munmap(hub_map, mmap_size);
	free(expected);
	free(frame);
	close(dev_fd);
	return bad || timeouts || dma_errors || !(status & IRQ_DMA_TRF) ? 1 : 0;
}
