// SPDX-License-Identifier: GPL-2.0
/*
 * PIO driver for RP1
 *
 * Copyright (C) 2023-2024 Raspberry Pi Ltd.
 *
 * Parts of this driver are based on:
 *  - vcio.c, by Noralf Trønnes
 *    Copyright (C) 2010 Broadcom
 *    Copyright (C) 2015 Noralf Trønnes
 *    Copyright (C) 2021 Raspberry Pi (Trading) Ltd.
 *  - bcm2835_smi.c & bcm2835_smi_dev.c by Luke Wren
 *    Copyright (c) 2015 Raspberry Pi (Trading) Ltd.
 */

#include <linux/cdev.h>
#include <linux/completion.h>
#include <linux/compat.h>
#include <linux/device.h>
#include <linux/dmaengine.h>
#include <linux/dma-mapping.h>
#include <linux/fs.h>
#include <linux/genalloc.h>
#include <linux/init.h>
#include <linux/io.h>
#include <linux/ioctl.h>
#include <linux/jiffies.h>
#include <linux/mm.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/pagemap.h>
#include <linux/pio_rp1.h>
#include <linux/platform_device.h>
#include <linux/rp1-firmware.h>
#include <linux/sched/mm.h>
#include <linux/semaphore.h>
#include <linux/slab.h>
#include <linux/spinlock.h>
#include <linux/uio.h>
#include <linux/uaccess.h>
#include <linux/vmalloc.h>
#include <uapi/misc/rp1_pio_if.h>

#include "rp1-fw-pio.h"

#define DRIVER_NAME		"rp1-pio"

#define RP1_PIO_SMS_COUNT	4
#define RP1_PIO_INSTR_COUNT	32

#define MAX_ARG_SIZE		256

#define RP1_PIO_FIFO_TX0	0x00
#define RP1_PIO_FIFO_TX1	0x04
#define RP1_PIO_FIFO_TX2	0x08
#define RP1_PIO_FIFO_TX3	0x0c
#define RP1_PIO_FIFO_RX0	0x10
#define RP1_PIO_FIFO_RX1	0x14
#define RP1_PIO_FIFO_RX2	0x18
#define RP1_PIO_FIFO_RX3	0x1c

#define RP1_PIO_DMACTRL_DEFAULT		0x80000104
#define RP1_PIO_DMA_MEM_WIDTH_BYTES	16
#define RP1_PIO_DMA_WAIT_TIMEOUT_MS	10000
#define HANDLER(_n, _f) \
	[_IOC_NR(PIO_IOC_ ## _n)] = { #_n, rp1_pio_ ## _f, _IOC_SIZE(PIO_IOC_ ## _n) }


#define ROUND_UP(x, y) (((x) + (y) - 1) - (((x) + (y) - 1) % (y)))

#define DMA_BOUNCE_BUFFER_SIZE 0x1000
#define DMA_BOUNCE_BUFFER_COUNT 16
#define DMA_BOUNCE_BUFFER_DEFAULT_COUNT 4
#define DMA_USER_TX_MAP_CACHE_COUNT 32
#define RP1_PIO_XFER_VEC_MAX_COUNT 8192
#define RP1_PIO_XFER_VEC_STACK_COUNT 64
#define RP1_PIO_TX_MMIO_FIFO_DEPTH_WORDS 8
#define RP1_PIO_TX_MMIO_MAX_WORDS_CAP 16384
#define RP1_PIO_FILE_MMAP_FIFO_PGOFF 1
#define RP1_PIO_FILE_MMAP_FIFO_WC_PGOFF 2
#define RP1_PIO_STREAM_DENSE_VEC_MIN_COUNT 256
#define RP1_PIO_STREAM_DENSE_VEC_COALESCE_BYTES 8192

static bool rp1_pio_tx_align_128b = true;
module_param_named(tx_align_128b, rp1_pio_tx_align_128b, bool, 0644);
MODULE_PARM_DESC(tx_align_128b,
		 "Prefer 16-byte-aligned TX DMA descriptors so RP1 can use 128-bit memory fetches");

static bool rp1_pio_tx_use_cyclic;
module_param_named(tx_use_cyclic, rp1_pio_tx_use_cyclic, bool, 0644);
MODULE_PARM_DESC(tx_use_cyclic,
		 "Enable experimental cyclic DMA for TX instead of the default SG path");

static unsigned int rp1_pio_tx_min_buf_count = DMA_BOUNCE_BUFFER_DEFAULT_COUNT;
module_param_named(tx_min_buf_count, rp1_pio_tx_min_buf_count, uint, 0644);
MODULE_PARM_DESC(tx_min_buf_count,
		 "Minimum number of internal TX bounce buffers to allocate per SM");

static unsigned int rp1_pio_tx_slot_floor_bytes;
module_param_named(tx_slot_floor_bytes, rp1_pio_tx_slot_floor_bytes, uint, 0644);
MODULE_PARM_DESC(tx_slot_floor_bytes,
		 "Experimental: minimum internal TX DMA slot size; larger values can raise slow-consumer bulk throughput at the cost of deeper buffering");

static bool rp1_pio_tx_use_sram;
module_param_named(tx_use_sram, rp1_pio_tx_use_sram, bool, 0644);
MODULE_PARM_DESC(tx_use_sram,
		 "Experimental: prefer DT-provided RP1 SRAM-backed TX bounce buffers when the configured ring fits");

static bool rp1_pio_tx_use_user_pages = true;
module_param_named(tx_use_user_pages, rp1_pio_tx_use_user_pages, bool, 0644);
MODULE_PARM_DESC(tx_use_user_pages,
		 "Experimental: DMA large TX transfers directly from pinned userspace pages");

static bool rp1_pio_tx_use_user_pages_vec = true;
module_param_named(tx_use_user_pages_vec, rp1_pio_tx_use_user_pages_vec, bool, 0644);
MODULE_PARM_DESC(tx_use_user_pages_vec,
		 "Experimental: DMA large fragmented TX batches directly from pinned userspace pages");

static unsigned int rp1_pio_tx_user_pages_min_bytes = 256 * 1024;
module_param_named(tx_user_pages_min_bytes, rp1_pio_tx_user_pages_min_bytes, uint, 0644);
MODULE_PARM_DESC(tx_user_pages_min_bytes,
		 "Minimum TX byte count before attempting direct DMA from pinned userspace pages");

static unsigned int rp1_pio_tx_user_pages_cache_min_bytes = PAGE_SIZE;
module_param_named(tx_user_pages_cache_min_bytes, rp1_pio_tx_user_pages_cache_min_bytes,
		   uint, 0644);
MODULE_PARM_DESC(tx_user_pages_cache_min_bytes,
		 "Minimum TX byte count before populating the cached user-pages DMA map set");

static bool rp1_pio_tx_cache_user_pages = true;
module_param_named(tx_cache_user_pages, rp1_pio_tx_cache_user_pages, bool, 0644);
MODULE_PARM_DESC(tx_cache_user_pages,
		 "Cache pinned userspace TX mappings for repeated transfers of the same buffer");

static bool rp1_pio_tx_skip_cpu_sync;
module_param_named(tx_skip_cpu_sync, rp1_pio_tx_skip_cpu_sync, bool, 0644);
MODULE_PARM_DESC(tx_skip_cpu_sync,
		 "Experimental: skip post-TX dma_sync_*_for_cpu for cached userspace TX mappings");

static bool rp1_pio_tx_reuse_desc;
module_param_named(tx_reuse_desc, rp1_pio_tx_reuse_desc, bool, 0644);
MODULE_PARM_DESC(tx_reuse_desc,
		 "Experimental: reuse prepared TX DMA descriptors for repeated transfers of the same cached userspace buffer");

static bool rp1_pio_tx_use_mmio = true;
module_param_named(tx_use_mmio, rp1_pio_tx_use_mmio, bool, 0644);
MODULE_PARM_DESC(tx_use_mmio,
		 "Use direct host MMIO writes for very small TX transfers when the SM TX FIFO has enough free space");

static bool rp1_pio_tx_mmio_blind;
module_param_named(tx_mmio_blind, rp1_pio_tx_mmio_blind, bool, 0644);
MODULE_PARM_DESC(tx_mmio_blind,
		 "Experimental: write TX FIFO words via MMIO without querying FIFO level first; can stall if the SM stops consuming");

static bool rp1_pio_tx_mmio_large;
module_param_named(tx_mmio_large, rp1_pio_tx_mmio_large, bool, 0644);
MODULE_PARM_DESC(tx_mmio_large,
		 "Experimental: keep large TX requests on the MMIO path by chunking them through the staging buffer instead of falling back to DMA");

static unsigned int rp1_pio_tx_mmio_max_words = RP1_PIO_TX_MMIO_FIFO_DEPTH_WORDS;
module_param_named(tx_mmio_max_words, rp1_pio_tx_mmio_max_words, uint, 0644);
MODULE_PARM_DESC(tx_mmio_max_words,
		 "Maximum number of 32-bit TX words to write directly via MMIO instead of arming DMA");

static unsigned int rp1_pio_tx_batch_mmio_max_words = 128;
module_param_named(tx_batch_mmio_max_words, rp1_pio_tx_batch_mmio_max_words, uint, 0644);
MODULE_PARM_DESC(tx_batch_mmio_max_words,
		 "Maximum number of 32-bit TX words to write directly via MMIO for one batched vector transfer");

static bool rp1_pio_tx_sync_mmio_read_flush;
module_param_named(tx_sync_mmio_read_flush, rp1_pio_tx_sync_mmio_read_flush, bool, 0644);
MODULE_PARM_DESC(tx_sync_mmio_read_flush,
		 "Perform an MMIO read from the SM TX FIFO port before TX_SYNC drain to force posted host writes, including WC FIFO-map writes, out to RP1");

static bool rp1_pio_tx_mmio_user_pages = true;
module_param_named(tx_mmio_user_pages, rp1_pio_tx_mmio_user_pages, bool, 0644);
MODULE_PARM_DESC(tx_mmio_user_pages,
		 "Experimental: feed large contiguous TX writes from cached pinned user pages instead of copying into the MMIO staging buffer");

static unsigned int rp1_pio_tx_mmio_user_pages_min_bytes = 64 * 1024;
module_param_named(tx_mmio_user_pages_min_bytes, rp1_pio_tx_mmio_user_pages_min_bytes,
		   uint, 0644);
MODULE_PARM_DESC(tx_mmio_user_pages_min_bytes,
		 "Minimum TX byte count before attempting cached pinned-user MMIO instead of staging-copy MMIO");

static bool rp1_pio_tx_stream_use_cyclic;
module_param_named(tx_stream_use_cyclic, rp1_pio_tx_stream_use_cyclic, bool, 0644);
MODULE_PARM_DESC(tx_stream_use_cyclic,
		 "Experimental: keep a cyclic TX DMA ring armed for fd-bound stream writes");

static unsigned int rp1_pio_tx_stream_cyclic_period_bytes;
module_param_named(tx_stream_cyclic_period_bytes, rp1_pio_tx_stream_cyclic_period_bytes, uint, 0644);
MODULE_PARM_DESC(tx_stream_cyclic_period_bytes,
		 "Experimental: fixed cyclic TX stream frame size in bytes; stream writes must be a multiple of this value");

static unsigned int rp1_pio_tx_stream_coalesce_bytes;
module_param_named(tx_stream_coalesce_bytes, rp1_pio_tx_stream_coalesce_bytes, uint, 0644);
MODULE_PARM_DESC(tx_stream_coalesce_bytes,
		 "Experimental: buffer fd-bound stream writes until at least this many bytes are queued before submitting them to PIO; 0 disables coalescing");

static bool rp1_pio_tx_stream_use_vec;
module_param_named(tx_stream_use_vec, rp1_pio_tx_stream_use_vec, bool, 0644);
MODULE_PARM_DESC(tx_stream_use_vec,
		 "Experimental: route fragmented user-backed stream writes through the vector MMIO/DMA fast path");

static bool rp1_pio_tx_stream_dense_vec_coalesce = true;
module_param_named(tx_stream_dense_vec_coalesce, rp1_pio_tx_stream_dense_vec_coalesce, bool, 0644);
MODULE_PARM_DESC(tx_stream_dense_vec_coalesce,
		 "Experimental: raise the stream coalesce threshold for very dense iovecs to amortize fragmented writev setup");

static unsigned int rp1_pio_tx_ioctl_coalesce_bytes;
module_param_named(tx_ioctl_coalesce_bytes, rp1_pio_tx_ioctl_coalesce_bytes, uint, 0644);
MODULE_PARM_DESC(tx_ioctl_coalesce_bytes,
		 "Experimental: buffer small TX ioctls until at least this many bytes are queued before submitting them to PIO; 0 disables coalescing");

struct dma_xfer_state {
	struct dma_info *dma;
	void (*callback)(void *param);
	void *callback_param;
	unsigned int slots_done;
};

struct dma_buf_info {
	void *buf;
	dma_addr_t dma_addr;
	struct scatterlist sgl;
};

struct dma_user_tx_map {
	struct device *dev;
	const void __user *userbuf;
	size_t bytes;
	struct mm_struct *mm;
	struct page **pages;
	struct sg_table sgt;
	struct dma_async_tx_descriptor *desc;
	void *vaddr;
	unsigned int npages;
};

struct dma_user_tx_vec_map {
	struct device *dev;
	struct mm_struct *mm;
	struct page **pages;
	struct sg_table sgt;
	unsigned int npages;
};

struct dma_user_tx_xfer {
	struct completion done;
};

struct dma_stream_cyclic_state {
	struct dma_info *dma;
	atomic_t queued_periods;
	atomic_t completed_periods;
	unsigned int period_bytes;
	unsigned int period_count;
	bool started;
	bool paused;
};

struct dma_info {
	struct semaphore buf_sem;
	struct dma_chan *chan;
	struct device *alloc_dev;
	void *buf_base;
	dma_addr_t buf_base_dma_addr;
	size_t alloc_buf_size;
	size_t buf_size;
	size_t buf_count;
	struct gen_pool *tx_sram_pool;
	void *tx_sram_buf_base;
	dma_addr_t tx_sram_buf_base_dma_addr;
	size_t tx_sram_buf_size;
	size_t tx_sram_total_size;
	unsigned int head_idx;
	unsigned int tail_idx;
	struct dma_buf_info bufs[DMA_BOUNCE_BUFFER_COUNT];
	struct dma_buf_info tx_sram_bufs[DMA_BOUNCE_BUFFER_COUNT];
	struct dma_user_tx_map user_tx_maps[DMA_USER_TX_MAP_CACHE_COUNT];
	unsigned int user_tx_map_next;
	struct dma_stream_cyclic_state stream_cyclic;
};

struct dma_cyclic_tx_state {
	struct dma_info *dma;
	atomic_t completed_periods;
	unsigned int total_periods;
};

struct rp1_pio_device {
	struct platform_device *pdev;
	struct rp1_firmware *fw;
	uint16_t fw_pio_base;
	uint16_t fw_pio_count;
	dev_t dev_num;
	struct class *dev_class;
	struct cdev cdev;
	void __iomem *membase;
	phys_addr_t phys_addr;
	struct gen_pool *sram_pool;
	uint32_t claimed_sms;
	uint32_t claimed_dmas;
	struct mutex lock;
	struct mutex instr_mutex;
	struct dma_info dma_configs[RP1_PIO_SMS_COUNT][RP1_PIO_DIR_COUNT];
	uint32_t used_instrs;
	uint8_t instr_refcounts[RP1_PIO_INSTR_COUNT];
	uint16_t instrs[RP1_PIO_INSTR_COUNT];
	uint client_count;
};

struct rp1_pio_client {
	struct rp1_pio_device *pio;
	uint32_t claimed_sms;
	uint32_t claimed_instrs;
	uint32_t claimed_dmas;
	struct mutex vec_lock;
	struct mutex mmio_lock;
	struct mutex stream_lock;
	struct rp1_pio_xfer_vec32 *xfer_vecs;
	unsigned int xfer_vec_capacity;
	u32 *mmio_words;
	size_t mmio_word_capacity;
	u32 *stream_pending_words;
	size_t stream_pending_word_capacity;
	size_t stream_pending_bytes;
	uint16_t stream_pending_sm;
	uint16_t stream_tx_sm;
	bool stream_tx_bound;
	int error;
};

struct rp1_pio_user_vec_cursor {
	const struct rp1_pio_xfer_vec32 *vecs;
	unsigned int count;
	unsigned int idx;
	const char __user *src;
	size_t bytes_left;
};

static struct rp1_pio_device *g_pio;

static void rp1_pio_tx_user_map_release(struct dma_user_tx_map *map);
static void rp1_pio_tx_user_maps_release(struct dma_info *dma);
static int rp1_pio_sm_tx_user_vec_direct(struct rp1_pio_device *pio,
					 struct dma_info *dma,
					 const struct rp1_pio_xfer_vec32 *vecs,
					 unsigned int count,
					 size_t total_bytes);
static int rp1_pio_sm_tx_submit_prepared_sg(struct rp1_pio_device *pio,
					    struct dma_info *dma,
					    struct scatterlist *sgl,
					    unsigned int sg_count);
static int rp1_pio_sm_tx_mmio_words(struct rp1_pio_client *client, uint sm,
				    const u32 *words, size_t word_count,
				    unsigned int max_words);
static int rp1_pio_sm_tx_user_mmio_mapped(struct rp1_pio_client *client, uint sm,
					  struct dma_info *dma,
					  const void __user *userbuf,
					  size_t bytes,
					  unsigned int max_words);
static int rp1_pio_sm_tx_sync_locked(struct rp1_pio_client *client, uint16_t sm,
				     uint32_t flags);
int rp1_pio_sm_xfer_data(struct rp1_pio_client *client, uint sm, uint dir,
			 uint data_bytes, void *data, dma_addr_t dma_addr,
			 void (*callback)(void *param), void *param);
static void rp1_pio_dma_stream_cyclic_reset(struct dma_info *dma);

static u32 *rp1_pio_client_mmio_words_lock(struct rp1_pio_client *client,
					   size_t word_count)
{
	if (!client->mmio_words || word_count > client->mmio_word_capacity)
		return NULL;

	mutex_lock(&client->mmio_lock);
	if (!client->mmio_words || word_count > client->mmio_word_capacity) {
		mutex_unlock(&client->mmio_lock);
		return NULL;
	}

	return client->mmio_words;
}

static void rp1_pio_client_mmio_words_unlock(struct rp1_pio_client *client)
{
	mutex_unlock(&client->mmio_lock);
}

static int rp1_pio_sm_tx_user_mmio_chunked(struct rp1_pio_client *client, uint sm,
					   const void __user *userbuf, size_t bytes,
					   unsigned int max_words)
{
	u32 *words;
	size_t bytes_left = bytes;
	const char __user *src = userbuf;
	size_t max_bytes;
	int ret = 0;

	if (!rp1_pio_tx_use_mmio || !client->pio->membase || !bytes || (bytes & 3))
		return -EAGAIN;

	max_words = min_t(unsigned int, max_words, RP1_PIO_TX_MMIO_MAX_WORDS_CAP);
	if (!max_words)
		return -EAGAIN;

	max_bytes = (size_t)max_words * sizeof(*words);
	if (bytes > max_bytes && !(rp1_pio_tx_mmio_blind && rp1_pio_tx_mmio_large))
		return -EAGAIN;

	if (fault_in_readable(userbuf, bytes))
		return -EFAULT;

	words = rp1_pio_client_mmio_words_lock(client, max_words);
	if (!words)
		return -EAGAIN;

	while (bytes_left) {
		size_t chunk_bytes = min(bytes_left, max_bytes);

		if (copy_from_user(words, src, chunk_bytes)) {
			ret = -EFAULT;
			break;
		}

		ret = rp1_pio_sm_tx_mmio_words(client, sm, words,
					       chunk_bytes / sizeof(*words),
					       max_words);
		if (ret)
			break;

		src += chunk_bytes;
		bytes_left -= chunk_bytes;
	}

	rp1_pio_client_mmio_words_unlock(client);
	return ret;
}

static void __iomem *rp1_pio_sm_fifo_addr(struct rp1_pio_device *pio, uint sm, uint dir)
{
	unsigned int fifo_off = sm * (RP1_PIO_FIFO_TX1 - RP1_PIO_FIFO_TX0);

	if (dir == RP1_PIO_DIR_TO_SM)
		fifo_off += RP1_PIO_FIFO_TX0;
	else
		fifo_off += RP1_PIO_FIFO_RX0;

	return pio->membase + fifo_off;
}

static unsigned int rp1_pio_sm_fifo_offset(uint sm, uint dir)
{
	unsigned int fifo_off = sm * (RP1_PIO_FIFO_TX1 - RP1_PIO_FIFO_TX0);

	if (dir == RP1_PIO_DIR_TO_SM)
		fifo_off += RP1_PIO_FIFO_TX0;
	else
		fifo_off += RP1_PIO_FIFO_RX0;

	return fifo_off;
}

static int rp1_pio_sm_tx_mmio_words(struct rp1_pio_client *client, uint sm,
				    const u32 *words, size_t word_count,
				    unsigned int max_words)
{
	struct rp1_pio_sm_fifo_state_args fifo_state = {
		.sm = (uint16_t)sm,
		.tx = true,
	};
	size_t remaining = word_count;
	unsigned long timeout;
	const u32 *src = words;
	int ret;

	if (!rp1_pio_tx_use_mmio || !client->pio->membase || !word_count)
		return -EAGAIN;

	max_words = min_t(unsigned int, max_words,
			  RP1_PIO_TX_MMIO_MAX_WORDS_CAP);
	if (word_count > max_words)
		return -EAGAIN;

	if (rp1_pio_tx_mmio_blind) {
		iowrite32_rep(rp1_pio_sm_fifo_addr(client->pio, sm,
						   RP1_PIO_DIR_TO_SM),
			      words, word_count);
		return 0;
	}

	timeout = jiffies + msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS);

	while (remaining) {
		size_t free_words;
		size_t chunk_words;

		ret = rp1_pio_sm_fifo_state(client, &fifo_state);
		if (ret < 0)
			return (remaining == word_count) ? -EAGAIN : ret;

		free_words = RP1_PIO_TX_MMIO_FIFO_DEPTH_WORDS - fifo_state.level;
		if (!free_words) {
			if (time_after_eq(jiffies, timeout))
				return -ETIMEDOUT;
			cpu_relax();
			continue;
		}

		chunk_words = min(remaining, free_words);
		iowrite32_rep(rp1_pio_sm_fifo_addr(client->pio, sm,
						   RP1_PIO_DIR_TO_SM),
			      src, chunk_words);
		src += chunk_words;
		remaining -= chunk_words;
	}

	return 0;
}

static int rp1_pio_sm_tx_mmio_try(struct rp1_pio_client *client, uint sm,
				  const u32 *words, size_t word_count,
				  unsigned int max_words)
{
	struct rp1_pio_sm_fifo_state_args fifo_state = {
		.sm = (uint16_t)sm,
		.tx = true,
	};
	size_t free_words;
	int ret;

	if (!rp1_pio_tx_use_mmio || !client->pio->membase || !word_count)
		return -EAGAIN;

	max_words = min_t(unsigned int, max_words,
			  RP1_PIO_TX_MMIO_MAX_WORDS_CAP);
	if (word_count > max_words)
		return -EAGAIN;

	if (rp1_pio_tx_mmio_blind) {
		iowrite32_rep(rp1_pio_sm_fifo_addr(client->pio, sm,
						   RP1_PIO_DIR_TO_SM),
			      words, word_count);
		return 0;
	}

	ret = rp1_pio_sm_fifo_state(client, &fifo_state);
	if (ret < 0)
		return -EAGAIN;

	free_words = RP1_PIO_TX_MMIO_FIFO_DEPTH_WORDS - fifo_state.level;
	if (free_words < word_count)
		return -EAGAIN;

	iowrite32_rep(rp1_pio_sm_fifo_addr(client->pio, sm, RP1_PIO_DIR_TO_SM),
		      words, word_count);
	return 0;
}

static int rp1_pio_sm_tx_mmio(struct rp1_pio_client *client, uint sm,
			      const u32 *words, size_t word_count)
{
	return rp1_pio_sm_tx_mmio_words(client, sm, words, word_count,
					rp1_pio_tx_mmio_max_words);
}

static int rp1_pio_sm_tx_user_mmio(struct rp1_pio_client *client, uint sm,
				   const void __user *userbuf, size_t bytes)
{
	return rp1_pio_sm_tx_user_mmio_chunked(client, sm, userbuf, bytes,
					       rp1_pio_tx_mmio_max_words);
}

static struct rp1_pio_xfer_vec32 *
rp1_pio_client_xfer_vecs_lock(struct rp1_pio_client *client, unsigned int count)
{
	struct rp1_pio_xfer_vec32 *vecs;

	mutex_lock(&client->vec_lock);
	if (client->xfer_vecs && client->xfer_vec_capacity >= count)
		return client->xfer_vecs;

	vecs = kvmalloc_array(count, sizeof(*vecs), GFP_KERNEL);
	if (!vecs) {
		mutex_unlock(&client->vec_lock);
		return ERR_PTR(-ENOMEM);
	}

	kvfree(client->xfer_vecs);
	client->xfer_vecs = vecs;
	client->xfer_vec_capacity = count;
	return vecs;
}

static void rp1_pio_client_xfer_vecs_unlock(struct rp1_pio_client *client)
{
	mutex_unlock(&client->vec_lock);
}

static bool rp1_pio_stream_iter_contiguous_userbuf(struct iov_iter *from,
						   const void __user **userbuf_out,
						   size_t *bytes_out)
{
	size_t remaining = iov_iter_count(from);

	*userbuf_out = NULL;
	*bytes_out = 0;

	if (!remaining || !user_backed_iter(from) || (remaining & 3))
		return false;

	if (iter_is_ubuf(from)) {
		*userbuf_out = iter_iov_addr(from);
		*bytes_out = remaining;
		return true;
	}

	if (iter_is_iovec(from)) {
		const struct iovec *iov = iter_iov(from);
		size_t offset = from->iov_offset;
		unsigned long nr_segs = from->nr_segs;
		const void __user *base = NULL;
		uintptr_t expected = 0;

		while (nr_segs && remaining) {
			size_t seg_bytes = min_t(size_t, remaining,
						 iov->iov_len - offset);
			uintptr_t start;

			if (!seg_bytes) {
				iov++;
				nr_segs--;
				offset = 0;
				continue;
			}

			start = (uintptr_t)((const char __user *)iov->iov_base + offset);
			if (!base) {
				base = (const void __user *)start;
				expected = start;
			}

			if (start != expected)
				return false;

			expected += seg_bytes;
			remaining -= seg_bytes;
			iov++;
			nr_segs--;
			offset = 0;
		}

		if (!remaining && base) {
			*userbuf_out = base;
			*bytes_out = expected - (uintptr_t)base;
			return true;
		}
	}

	return false;
}

static int rp1_pio_user_vec_cursor_advance(struct rp1_pio_user_vec_cursor *cursor)
{
	while (cursor->idx < cursor->count) {
		const struct rp1_pio_xfer_vec32 *vec = &cursor->vecs[cursor->idx++];

		if (!vec->data_bytes)
			continue;
		if (!vec->data)
			return -EINVAL;

		cursor->src = u64_to_user_ptr(vec->data);
		cursor->bytes_left = vec->data_bytes;
		return 0;
	}

	cursor->src = NULL;
	cursor->bytes_left = 0;
	return 1;
}

static int rp1_pio_user_vec_copy(void *dst, size_t bytes,
				 struct rp1_pio_user_vec_cursor *cursor)
{
	char *dstp = dst;

	while (bytes) {
		size_t copy_bytes;
		int ret;

		if (!cursor->bytes_left) {
			ret = rp1_pio_user_vec_cursor_advance(cursor);
			if (ret)
				return (ret == 1) ? -EINVAL : ret;
		}

		copy_bytes = min(bytes, cursor->bytes_left);
		if (copy_from_user(dstp, cursor->src, copy_bytes))
			return -EFAULT;

		dstp += copy_bytes;
		cursor->src += copy_bytes;
		cursor->bytes_left -= copy_bytes;
		bytes -= copy_bytes;
	}

	return 0;
}

static bool rp1_pio_tx_user_vec_contiguous(const struct rp1_pio_xfer_vec32 *vecs,
					   unsigned int count,
					   const void __user **userbuf_out,
					   size_t *bytes_out)
{
	const void __user *base = NULL;
	uintptr_t expected = 0;
	size_t total = 0;
	unsigned int i;

	for (i = 0; i < count; i++) {
		const void __user *userbuf = u64_to_user_ptr(vecs[i].data);
		size_t bytes = vecs[i].data_bytes;
		uintptr_t start;

		if (!bytes)
			continue;

		start = (uintptr_t)userbuf;
		if (!base) {
			base = userbuf;
			expected = start;
		}

		if (start != expected)
			return false;
		if (bytes > SIZE_MAX - total)
			return false;

		total += bytes;
		expected += bytes;
	}

	if (!base || !total)
		return false;

	*userbuf_out = base;
	*bytes_out = total;
	return true;
}

static int rp1_pio_stream_iter_vec_count(struct iov_iter *from,
					 unsigned int *count_out)
{
	size_t remaining = iov_iter_count(from);

	*count_out = 0;

	if (!remaining || !user_backed_iter(from))
		return -EAGAIN;

	if (iter_is_ubuf(from)) {
		if (remaining & 3)
			return -EAGAIN;

		*count_out = 1;
		return 0;
	}

	if (iter_is_iovec(from)) {
		if (from->nr_segs > RP1_PIO_XFER_VEC_MAX_COUNT)
			return -EAGAIN;

		*count_out = from->nr_segs;
		return 0;
	}

	return -EAGAIN;
}

static int rp1_pio_stream_iter_build_vecs(struct iov_iter *from,
					  struct rp1_pio_xfer_vec32 *vecs,
					  unsigned int vec_capacity,
					  unsigned int *count_out)
{
	size_t remaining = iov_iter_count(from);
	unsigned int count = 0;

	*count_out = 0;

	if (!remaining || !user_backed_iter(from))
		return -EAGAIN;

	if (iter_is_ubuf(from)) {
		if (remaining & 3)
			return -EAGAIN;
		if (!vec_capacity)
			return -E2BIG;

		vecs[0].data = (uintptr_t)iter_iov_addr(from);
		vecs[0].data_bytes = remaining;
		vecs[0].reserved = 0;
		*count_out = 1;
		return 0;
	}

	if (iter_is_iovec(from)) {
		const struct iovec *iov = iter_iov(from);
		size_t offset = from->iov_offset;
		unsigned long nr_segs = from->nr_segs;

		if (nr_segs > vec_capacity)
			return -E2BIG;

		while (nr_segs && remaining) {
			size_t seg_bytes = min_t(size_t, remaining,
						 iov->iov_len - offset);

			if (seg_bytes) {
				if (seg_bytes & 3)
					return -EAGAIN;

				vecs[count].data =
					(uintptr_t)((const char __user *)iov->iov_base + offset);
				vecs[count].data_bytes = seg_bytes;
				vecs[count].reserved = 0;
				count++;
				remaining -= seg_bytes;
			}

			iov++;
			nr_segs--;
			offset = 0;
		}

		if (remaining || !count)
			return -EAGAIN;
		*count_out = count;
		return 0;
	}

	return -EAGAIN;
}

static int rp1_pio_message(struct rp1_pio_device *pio,
			   uint16_t op, const void *data, unsigned int data_len)
{
	uint32_t rc;
	int ret;

	if (op >= pio->fw_pio_count)
		return -EOPNOTSUPP;
	ret = rp1_firmware_message(pio->fw, pio->fw_pio_base + op,
				   data, data_len,
				   &rc, sizeof(rc));
	if (ret == 4)
		ret = rc;
	return ret;
}

static int rp1_pio_message_resp(struct rp1_pio_device *pio,
				uint16_t op, const void *data, unsigned int data_len,
				void *resp, void __user *userbuf, unsigned int resp_len)
{
	uint32_t resp_buf[1 + 32];
	int ret;

	if (op >= pio->fw_pio_count)
		return -EOPNOTSUPP;
	if (resp_len + 4 >= sizeof(resp_buf))
		return -EINVAL;
	if (!resp && !userbuf)
		return -EINVAL;
	ret = rp1_firmware_message(pio->fw, pio->fw_pio_base + op,
				   data, data_len,
				   resp_buf, resp_len + 4);
	if (ret >= 4 && !resp_buf[0]) {
		ret -= 4;
		if (resp)
			memcpy(resp, &resp_buf[1], ret);
		else if (copy_to_user(userbuf, &resp_buf[1], ret))
			ret = -EFAULT;
	} else if (ret >= 0) {
		ret = -EIO;
	}
	return ret;
}

static int rp1_pio_read_hw(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_device *pio = client->pio;
	struct rp1_access_hw_args *args = param;

	return rp1_pio_message_resp(pio, READ_HW,
				    args, 8, NULL, args->data, args->len);
}

static int rp1_pio_write_hw(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_device *pio = client->pio;
	struct rp1_access_hw_args *args = param;
	uint32_t write_buf[32 + 1];
	int len;

	len = min(args->len, sizeof(write_buf) - 4);
	write_buf[0] = args->addr;
	if (copy_from_user(&write_buf[1], args->data, len))
		return -EFAULT;
	return rp1_firmware_message(pio->fw, pio->fw_pio_base + WRITE_HW,
				    write_buf, 4 + len, NULL, 0);
}

static int rp1_pio_find_program(struct rp1_pio_device *pio,
				struct rp1_pio_add_program_args *prog)
{
	uint start, end, prog_size;
	uint32_t used_mask;
	uint i;

	start = (prog->origin != RP1_PIO_ORIGIN_ANY) ? prog->origin : 0;
	end = (prog->origin != RP1_PIO_ORIGIN_ANY) ? prog->origin :
			(RP1_PIO_INSTRUCTION_COUNT - prog->num_instrs);
	prog_size = sizeof(prog->instrs[0]) * prog->num_instrs;
	used_mask = (uint32_t)(~0) >> (32 - prog->num_instrs);

	/* Find the best match */
	for (i = start; i <= end; i++) {
		uint32_t mask = used_mask << i;

		if ((pio->used_instrs & mask) != mask)
			continue;
		if (!memcmp(pio->instrs + i, prog->instrs, prog_size))
			return i;
	}

	return -1;
}

int rp1_pio_can_add_program(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_add_program_args *args = param;
	struct rp1_pio_device *pio = client->pio;
	int offset;

	if (args->num_instrs > RP1_PIO_INSTR_COUNT ||
		((args->origin != RP1_PIO_ORIGIN_ANY) &&
		 (args->origin >= RP1_PIO_INSTR_COUNT ||
		  ((args->origin + args->num_instrs) > RP1_PIO_INSTR_COUNT))))
		return -EINVAL;

	mutex_lock(&pio->instr_mutex);
	offset = rp1_pio_find_program(pio, args);
	mutex_unlock(&pio->instr_mutex);
	if (offset >= 0)
		return offset;

	/* Don't send the instructions, just the header */
	return rp1_pio_message(pio, PIO_CAN_ADD_PROGRAM, args,
			       offsetof(struct rp1_pio_add_program_args, instrs));
}
EXPORT_SYMBOL_GPL(rp1_pio_can_add_program);

int rp1_pio_add_program(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_add_program_args *args = param;
	struct rp1_pio_device *pio = client->pio;
	int offset;
	uint i;

	if (args->num_instrs > RP1_PIO_INSTR_COUNT ||
		((args->origin != RP1_PIO_ORIGIN_ANY) &&
		 (args->origin >= RP1_PIO_INSTR_COUNT ||
		  ((args->origin + args->num_instrs) > RP1_PIO_INSTR_COUNT))))
		return -EINVAL;

	mutex_lock(&pio->instr_mutex);
	offset = rp1_pio_find_program(pio, args);
	if (offset < 0)
		offset = rp1_pio_message(client->pio, PIO_ADD_PROGRAM, args, sizeof(*args));

	if (offset >= 0) {
		uint32_t used_mask;
		uint prog_size;

		used_mask = ((uint32_t)(~0) >> (-args->num_instrs & 0x1f)) << offset;
		prog_size = sizeof(args->instrs[0]) * args->num_instrs;

		if ((pio->used_instrs & used_mask) != used_mask) {
			pio->used_instrs |= used_mask;
			memcpy(pio->instrs + offset, args->instrs, prog_size);
		}
		client->claimed_instrs |= used_mask;
		for (i = 0; i < args->num_instrs; i++)
			pio->instr_refcounts[offset + i]++;
	}
	mutex_unlock(&pio->instr_mutex);
	return offset;
}
EXPORT_SYMBOL_GPL(rp1_pio_add_program);

static void rp1_pio_remove_instrs(struct rp1_pio_device *pio, uint32_t mask)
{
	struct rp1_pio_remove_program_args args;
	uint i;

	mutex_lock(&pio->instr_mutex);
	args.num_instrs = 0;
	for (i = 0; ; i++, mask >>= 1) {
		if ((mask & 1) && pio->instr_refcounts[i] && !--pio->instr_refcounts[i]) {
			pio->used_instrs &= ~(1 << i);
			args.num_instrs++;
		} else if (args.num_instrs) {
			args.origin = i - args.num_instrs;
			rp1_pio_message(pio, PIO_REMOVE_PROGRAM, &args, sizeof(args));
			args.num_instrs = 0;
		}
		if (!mask)
			break;
	}
	mutex_unlock(&pio->instr_mutex);
}

int rp1_pio_remove_program(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_remove_program_args *args = param;
	uint32_t used_mask;
	int ret = -ENOENT;

	if (args->num_instrs > RP1_PIO_INSTR_COUNT ||
		args->origin >= RP1_PIO_INSTR_COUNT ||
		(args->origin + args->num_instrs) > RP1_PIO_INSTR_COUNT)
		return -EINVAL;

	used_mask = ((uint32_t)(~0) >> (32 - args->num_instrs)) << args->origin;
	if ((client->claimed_instrs & used_mask) == used_mask) {
		client->claimed_instrs &= ~used_mask;
		rp1_pio_remove_instrs(client->pio, used_mask);
		ret = 0;
	}
	return ret;
}
EXPORT_SYMBOL_GPL(rp1_pio_remove_program);

int rp1_pio_clear_instr_mem(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_device *pio = client->pio;

	mutex_lock(&pio->instr_mutex);
	(void)rp1_pio_message(client->pio, PIO_CLEAR_INSTR_MEM, NULL, 0);
	memset(pio->instr_refcounts, 0, sizeof(pio->instr_refcounts));
	pio->used_instrs = 0;
	client->claimed_instrs = 0;
	mutex_unlock(&pio->instr_mutex);
	return 0;
}
EXPORT_SYMBOL_GPL(rp1_pio_clear_instr_mem);

int rp1_pio_sm_claim(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_claim_args *args = param;
	struct rp1_pio_device *pio = client->pio;
	int ret;

	mutex_lock(&pio->instr_mutex);
	ret = rp1_pio_message(client->pio, PIO_SM_CLAIM, args, sizeof(*args));
	if (ret >= 0) {
		if (args->mask)
			client->claimed_sms |= args->mask;
		else
			client->claimed_sms |= (1 << ret);
		pio->claimed_sms |= client->claimed_sms;
	}
	mutex_unlock(&pio->instr_mutex);
	return ret;
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_claim);

int rp1_pio_sm_unclaim(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_claim_args *args = param;
	struct rp1_pio_device *pio = client->pio;

	mutex_lock(&pio->instr_mutex);
	(void)rp1_pio_message(client->pio, PIO_SM_UNCLAIM, args, sizeof(*args));
	client->claimed_sms &= ~args->mask;
	pio->claimed_sms &= ~args->mask;
	mutex_unlock(&pio->instr_mutex);
	return 0;
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_unclaim);

int rp1_pio_sm_is_claimed(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_claim_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_IS_CLAIMED, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_is_claimed);

int rp1_pio_sm_init(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_init_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_INIT, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_init);

int rp1_pio_sm_set_config(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_set_config_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_SET_CONFIG, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_set_config);

int rp1_pio_sm_exec(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_exec_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_EXEC, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_exec);

int rp1_pio_sm_clear_fifos(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_clear_fifos_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_CLEAR_FIFOS, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_clear_fifos);

int rp1_pio_sm_set_clkdiv(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_set_clkdiv_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_SET_CLKDIV, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_set_clkdiv);

int rp1_pio_sm_set_pins(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_set_pins_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_SET_PINS, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_set_pins);

int rp1_pio_sm_set_pindirs(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_set_pindirs_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_SET_PINDIRS, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_set_pindirs);

int rp1_pio_sm_set_enabled(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_set_enabled_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_SET_ENABLED, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_set_enabled);

int rp1_pio_sm_restart(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_restart_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_RESTART, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_restart);

int rp1_pio_sm_clkdiv_restart(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_restart_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_CLKDIV_RESTART, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_clkdiv_restart);

int rp1_pio_sm_enable_sync(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_enable_sync_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_ENABLE_SYNC, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_enable_sync);

int rp1_pio_sm_put(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_put_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_PUT, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_put);

int rp1_pio_sm_get(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_get_args *args = param;
	int ret;

	ret = rp1_pio_message_resp(client->pio, PIO_SM_GET, args, sizeof(*args),
				   &args->data, NULL, sizeof(args->data));
	if (ret >= 0)
		return offsetof(struct rp1_pio_sm_get_args, data) + ret;
	return ret;
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_get);

int rp1_pio_sm_set_dmactrl(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_set_dmactrl_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_SET_DMACTRL, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_set_dmactrl);

int rp1_pio_sm_fifo_state(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_fifo_state_args *args = param;
	const int level_offset = offsetof(struct rp1_pio_sm_fifo_state_args, level);
	int ret;

	ret = rp1_pio_message_resp(client->pio, PIO_SM_FIFO_STATE, args, sizeof(*args),
				   &args->level, NULL, sizeof(*args) - level_offset);
	if (ret >= 0)
		return level_offset + ret;
	return ret;
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_fifo_state);

int rp1_pio_sm_drain_tx(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_clear_fifos_args *args = param;

	return rp1_pio_message(client->pio, PIO_SM_DRAIN_TX, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_drain_tx);

int rp1_pio_gpio_init(struct rp1_pio_client *client, void *param)
{
	struct rp1_gpio_init_args *args = param;

	return rp1_pio_message(client->pio, GPIO_INIT, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_gpio_init);

int rp1_pio_gpio_set_function(struct rp1_pio_client *client, void *param)
{
	struct rp1_gpio_set_function_args *args = param;

	return rp1_pio_message(client->pio, GPIO_SET_FUNCTION, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_gpio_set_function);

int rp1_pio_gpio_set_pulls(struct rp1_pio_client *client, void *param)
{
	struct rp1_gpio_set_pulls_args *args = param;

	return rp1_pio_message(client->pio, GPIO_SET_PULLS, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_gpio_set_pulls);

int rp1_pio_gpio_set_outover(struct rp1_pio_client *client, void *param)
{
	struct rp1_gpio_set_args *args = param;

	return rp1_pio_message(client->pio, GPIO_SET_OUTOVER, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_gpio_set_outover);

int rp1_pio_gpio_set_inover(struct rp1_pio_client *client, void *param)
{
	struct rp1_gpio_set_args *args = param;

	return rp1_pio_message(client->pio, GPIO_SET_INOVER, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_gpio_set_inover);

int rp1_pio_gpio_set_oeover(struct rp1_pio_client *client, void *param)
{
	struct rp1_gpio_set_args *args = param;

	return rp1_pio_message(client->pio, GPIO_SET_OEOVER, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_gpio_set_oeover);

int rp1_pio_gpio_set_input_enabled(struct rp1_pio_client *client, void *param)
{
	struct rp1_gpio_set_args *args = param;

	return rp1_pio_message(client->pio, GPIO_SET_INPUT_ENABLED, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_gpio_set_input_enabled);

int rp1_pio_gpio_set_drive_strength(struct rp1_pio_client *client, void *param)
{
	struct rp1_gpio_set_args *args = param;

	return rp1_pio_message(client->pio, GPIO_SET_DRIVE_STRENGTH, args, sizeof(*args));
}
EXPORT_SYMBOL_GPL(rp1_pio_gpio_set_drive_strength);

static void rp1_pio_sm_dma_callback(void *param)
{
	struct dma_info *dma = param;

	up(&dma->buf_sem);
}

static void rp1_pio_sm_tx_cyclic_callback(void *param)
{
	struct dma_cyclic_tx_state *state = param;

	if (atomic_inc_return(&state->completed_periods) >= state->total_periods)
		dmaengine_terminate_async(state->dma->chan);

	up(&state->dma->buf_sem);
}

static void rp1_pio_sm_tx_user_pages_callback(void *param)
{
	struct dma_user_tx_xfer *state = param;

	complete(&state->done);
}

static void rp1_pio_sm_kernel_dma_callback(void *param)
{
	struct dma_xfer_state *dxs = param;

	dxs->dma->tail_idx += dxs->slots_done ?: 1;
	up(&dxs->dma->buf_sem);

	if (dxs->callback)
		dxs->callback(dxs->callback_param);

	kfree(dxs);
}

static void rp1_pio_dma_init_bufs(struct dma_buf_info *bufs,
				  void *buf_base, dma_addr_t dma_addr,
				  size_t slot_size, size_t buf_count)
{
	unsigned int i;

	for (i = 0; i < buf_count; i++) {
		struct dma_buf_info *dbi = &bufs[i];

		dbi->buf = buf_base + (i * slot_size);
		dbi->dma_addr = dma_addr + (i * slot_size);
		sg_init_table(&dbi->sgl, 1);
		sg_dma_address(&dbi->sgl) = dbi->dma_addr;
	}

	for (; i < DMA_BOUNCE_BUFFER_COUNT; i++) {
		struct dma_buf_info *dbi = &bufs[i];

		dbi->buf = NULL;
		dbi->dma_addr = 0;
	}
}

static bool rp1_pio_dma_tx_uses_sram(struct dma_info *dma)
{
	return dma->tx_sram_buf_base != NULL;
}

static size_t rp1_pio_dma_tx_slot_bytes(struct dma_info *dma)
{
	if (rp1_pio_dma_tx_uses_sram(dma))
		return dma->tx_sram_buf_size;

	return dma->buf_size;
}

static size_t rp1_pio_tx_effective_buf_size(uint dir, size_t buf_size)
{
	size_t floor_bytes;

	if (dir != RP1_PIO_DIR_TO_SM || !rp1_pio_tx_slot_floor_bytes)
		return buf_size;

	floor_bytes = round_up(rp1_pio_tx_slot_floor_bytes, sizeof(u32));
	return max(buf_size, floor_bytes);
}

static size_t rp1_pio_dma_tx_ring_slot_bytes(struct dma_info *dma)
{
	if (rp1_pio_dma_tx_uses_sram(dma))
		return dma->tx_sram_buf_size;

	return dma->alloc_buf_size;
}

static size_t rp1_pio_stream_pending_capacity(struct rp1_pio_client *client,
					      struct dma_info *dma)
{
	size_t cap = client->stream_pending_word_capacity * sizeof(*client->stream_pending_words);

	cap = min(cap, rp1_pio_dma_tx_slot_bytes(dma));
	return cap & ~((size_t)sizeof(u32) - 1);
}

static size_t rp1_pio_stream_coalesce_threshold(struct rp1_pio_client *client,
						struct dma_info *dma,
						struct iov_iter *from)
{
	size_t threshold = min_t(size_t, rp1_pio_tx_stream_coalesce_bytes,
				 rp1_pio_stream_pending_capacity(client, dma));

	/* Dense iovecs are cheaper to coalesce once than to rewalk every fragment. */
	if (rp1_pio_tx_stream_dense_vec_coalesce &&
	    iter_is_iovec(from) &&
	    from->nr_segs >= RP1_PIO_STREAM_DENSE_VEC_MIN_COUNT)
		threshold = max(threshold,
				min_t(size_t, RP1_PIO_STREAM_DENSE_VEC_COALESCE_BYTES,
				      rp1_pio_stream_pending_capacity(client, dma)));

	return threshold;
}

static int rp1_pio_stream_flush_pending_locked(struct rp1_pio_client *client,
					       uint16_t sm, struct dma_info *dma)
{
	size_t bytes = client->stream_pending_bytes;
	int ret;

	if (!bytes)
		return 0;

	ret = rp1_pio_sm_xfer_data(client, sm, RP1_PIO_DIR_TO_SM, bytes,
				   client->stream_pending_words, 0, NULL, NULL);
	if (!ret) {
		client->stream_pending_bytes = 0;
		client->stream_pending_sm = (uint16_t)~0;
	}

	return ret;
}

static void *rp1_pio_dma_tx_buf_base(struct dma_info *dma)
{
	if (rp1_pio_dma_tx_uses_sram(dma))
		return dma->tx_sram_buf_base;

	return dma->buf_base;
}

static dma_addr_t rp1_pio_dma_tx_buf_base_dma_addr(struct dma_info *dma)
{
	if (rp1_pio_dma_tx_uses_sram(dma))
		return dma->tx_sram_buf_base_dma_addr;

	return dma->buf_base_dma_addr;
}

static struct dma_buf_info *rp1_pio_dma_tx_buf(struct dma_info *dma,
					       unsigned int slot)
{
	if (rp1_pio_dma_tx_uses_sram(dma))
		return &dma->tx_sram_bufs[slot];

	return &dma->bufs[slot];
}

static size_t rp1_pio_dma_tx_chunk_bytes(struct dma_info *dma, size_t bytes)
{
	size_t copy_bytes = min(bytes, rp1_pio_dma_tx_slot_bytes(dma));
	size_t aligned_bytes;

	if (!rp1_pio_tx_align_128b)
		return copy_bytes;

	/*
	 * The RP1 DW AXI DMA can fetch 128-bit words from memory while still
	 * feeding the 32-bit PIO FIFO, but only when the descriptor length is
	 * 16-byte aligned. Prefer aligned chunks and leave only a short tail
	 * descriptor when the total byte count isn't a multiple of 16.
	 */
	aligned_bytes = round_down(copy_bytes, RP1_PIO_DMA_MEM_WIDTH_BYTES);
	if (aligned_bytes)
		return aligned_bytes;

	return copy_bytes;
}

static bool rp1_pio_dma_stream_cyclic_enabled(struct dma_info *dma)
{
	struct dma_stream_cyclic_state *state = &dma->stream_cyclic;

	return rp1_pio_tx_stream_use_cyclic && state->period_bytes &&
	       state->period_count >= 2 && dma->buf_base && dma->chan &&
	       !rp1_pio_dma_tx_uses_sram(dma);
}

static unsigned int rp1_pio_dma_stream_cyclic_inflight(struct dma_info *dma)
{
	struct dma_stream_cyclic_state *state = &dma->stream_cyclic;
	unsigned int queued = atomic_read(&state->queued_periods);
	unsigned int completed = atomic_read(&state->completed_periods);

	if (completed >= queued)
		return 0;

	return queued - completed;
}

static unsigned int rp1_pio_dma_stream_cyclic_free_periods(struct dma_info *dma)
{
	struct dma_stream_cyclic_state *state = &dma->stream_cyclic;
	unsigned int inflight = rp1_pio_dma_stream_cyclic_inflight(dma);

	if (inflight >= state->period_count)
		return 0;

	return state->period_count - inflight;
}

static void rp1_pio_sm_tx_stream_cyclic_callback(void *param)
{
	struct dma_stream_cyclic_state *state = param;
	unsigned int completed = atomic_inc_return(&state->completed_periods);
	unsigned int queued = atomic_read(&state->queued_periods);

	if (completed > queued) {
		atomic_set(&state->completed_periods, queued);
		completed = queued;
	}

	if (completed >= queued && !READ_ONCE(state->paused) &&
	    dmaengine_pause(state->dma->chan) == 0)
		WRITE_ONCE(state->paused, true);

	up(&state->dma->buf_sem);
}

static void rp1_pio_dma_stream_cyclic_reset(struct dma_info *dma)
{
	struct dma_stream_cyclic_state *state = &dma->stream_cyclic;

	memset(state, 0, sizeof(*state));
	state->dma = dma;
}

static void rp1_pio_dma_stream_cyclic_stop(struct dma_info *dma)
{
	if (dma->stream_cyclic.started && dma->chan)
		dmaengine_terminate_sync(dma->chan);

	rp1_pio_dma_stream_cyclic_reset(dma);
}

static void rp1_pio_dma_stream_cyclic_init(struct dma_info *dma)
{
	struct dma_stream_cyclic_state *state = &dma->stream_cyclic;
	size_t ring_bytes;
	unsigned int period_bytes;

	rp1_pio_dma_stream_cyclic_reset(dma);

	if (!rp1_pio_tx_stream_use_cyclic || !rp1_pio_tx_stream_cyclic_period_bytes ||
	    !dma->buf_base || !dma->chan || rp1_pio_dma_tx_uses_sram(dma))
		return;

	period_bytes = rp1_pio_tx_stream_cyclic_period_bytes;
	ring_bytes = dma->alloc_buf_size * dma->buf_count;

	if ((period_bytes & 3) || period_bytes > dma->alloc_buf_size ||
	    !ring_bytes || (ring_bytes % period_bytes))
		return;

	state->period_bytes = period_bytes;
	state->period_count = ring_bytes / period_bytes;
	atomic_set(&state->queued_periods, 0);
	atomic_set(&state->completed_periods, 0);
}

static int rp1_pio_dma_stream_cyclic_start(struct rp1_pio_device *pio,
					   struct dma_info *dma)
{
	struct dma_stream_cyclic_state *state = &dma->stream_cyclic;
	struct platform_device *pdev = pio->pdev;
	struct dma_async_tx_descriptor *desc;
	struct device *dev = &pdev->dev;
	size_t ring_bytes;
	int ret;

	if (!rp1_pio_dma_stream_cyclic_enabled(dma))
		return -EAGAIN;

	if (state->started) {
		if (READ_ONCE(state->paused) &&
		    atomic_read(&state->queued_periods) >
		    atomic_read(&state->completed_periods)) {
			ret = dmaengine_resume(dma->chan);
			if (ret)
				return ret;
			WRITE_ONCE(state->paused, false);
		}
		return 0;
	}

	ring_bytes = (size_t)state->period_bytes * state->period_count;
	desc = dmaengine_prep_dma_cyclic(dma->chan, dma->buf_base_dma_addr,
					 ring_bytes, state->period_bytes,
					 DMA_MEM_TO_DEV,
					 DMA_PREP_INTERRUPT | DMA_CTRL_ACK);
	if (!desc) {
		dev_err(dev, "DMA stream cyclic preparation failed\n");
		return -EIO;
	}

	desc->callback = rp1_pio_sm_tx_stream_cyclic_callback;
	desc->callback_param = state;

	ret = dmaengine_submit(desc);
	if (ret < 0) {
		dev_err(dev, "DMA stream cyclic submit failed (%d)\n", ret);
		return ret;
	}

	dma_async_issue_pending(dma->chan);
	state->started = true;
	state->paused = false;

	return 0;
}

static ssize_t rp1_pio_sm_tx_stream_cyclic_write_iter(struct rp1_pio_client *client,
						      uint sm,
						      struct dma_info *dma,
						      struct iov_iter *from)
{
	struct dma_stream_cyclic_state *state = &dma->stream_cyclic;
	size_t total_bytes = iov_iter_count(from);
	size_t copied_total = 0;
	unsigned int periods_needed;
	unsigned int queued;
	int ret;

	(void)sm;

	if (!rp1_pio_dma_stream_cyclic_enabled(dma))
		return -EAGAIN;
	if (!total_bytes || (total_bytes % state->period_bytes))
		return -EAGAIN;

	periods_needed = total_bytes / state->period_bytes;
	if (periods_needed > state->period_count)
		return -EAGAIN;

	while (rp1_pio_dma_stream_cyclic_free_periods(dma) < periods_needed) {
		if (down_timeout(&dma->buf_sem,
				 msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS)))
			return -ETIMEDOUT;
	}

	queued = atomic_read(&state->queued_periods);
	while (copied_total < total_bytes) {
		size_t period_off = (queued % state->period_count) * state->period_bytes;
		void *dst = dma->buf_base + period_off;
		size_t copied;

		copied = copy_from_iter(dst, state->period_bytes, from);
		if (copied != state->period_bytes) {
			if (copied_total + copied)
				iov_iter_revert(from, copied_total + copied);
			return -EFAULT;
		}

		copied_total += state->period_bytes;
		queued++;
	}

	smp_wmb();
	atomic_set(&state->queued_periods, queued);

	ret = rp1_pio_dma_stream_cyclic_start(client->pio, dma);
	if (ret) {
		atomic_sub(periods_needed, &state->queued_periods);
		iov_iter_revert(from, copied_total);
		return ret;
	}

	if (READ_ONCE(state->paused) &&
	    atomic_read(&state->queued_periods) >
	    atomic_read(&state->completed_periods)) {
		ret = dmaengine_resume(dma->chan);
		if (ret) {
			atomic_sub(periods_needed, &state->queued_periods);
			iov_iter_revert(from, copied_total);
			return ret;
		}
		WRITE_ONCE(state->paused, false);
	}

	return total_bytes;
}

static int rp1_pio_dma_tx_wait_slot(struct rp1_pio_device *pio, struct dma_info *dma)
{
	struct device *dev = &pio->pdev->dev;

	if (!dma->buf_count)
		return -EINVAL;

	if (dma->head_idx - dma->tail_idx != dma->buf_count)
		return 0;

	if (down_timeout(&dma->buf_sem,
			 msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS))) {
		dev_err(dev, "DMA wait timed out\n");
		return -ETIMEDOUT;
	}

	return 0;
}

static struct dma_buf_info *rp1_pio_dma_tx_current_buf(struct dma_info *dma)
{
	return rp1_pio_dma_tx_buf(dma, dma->head_idx % dma->buf_count);
}

static int rp1_pio_sm_tx_submit_prepared_buf(struct rp1_pio_device *pio,
					     struct dma_info *dma,
					     size_t bytes)
{
	struct scatterlist *sg;
	struct dma_buf_info *dbi;

	dbi = rp1_pio_dma_tx_current_buf(dma);
	sg = &dbi->sgl;

	sg_dma_address(sg) = dbi->dma_addr;
	sg_dma_len(sg) = bytes;
	sg_mark_end(sg);

	return rp1_pio_sm_tx_submit_prepared_sg(pio, dma, sg, 1);
}

static int rp1_pio_sm_tx_mmio_prepared_buf(struct rp1_pio_client *client, uint sm,
					   struct dma_info *dma, size_t bytes)
{
	unsigned int max_words = min_t(unsigned int, rp1_pio_tx_mmio_max_words,
				       RP1_PIO_TX_MMIO_MAX_WORDS_CAP);
	size_t slot_bytes = rp1_pio_dma_tx_slot_bytes(dma);
	size_t bytes_left = bytes;

	if (!rp1_pio_tx_use_mmio || !client->pio->membase || !max_words ||
	    !slot_bytes || (bytes & 3))
		return -EAGAIN;

	/*
	 * Preserve FIFO ordering with any already queued DMA work. Once the
	 * stream ring goes down the synchronous MMIO path, head/tail advance
	 * together and the queue stays empty.
	 */
	if (dma->head_idx != dma->tail_idx)
		return -EAGAIN;

	while (bytes_left) {
		struct dma_buf_info *dbi = rp1_pio_dma_tx_current_buf(dma);
		const u32 *src = dbi->buf;
		size_t slot_chunk = min(bytes_left, slot_bytes);
		size_t words_left = slot_chunk / sizeof(*src);

		while (words_left) {
			size_t chunk_words = min_t(size_t, words_left, max_words);
			int ret;

			ret = rp1_pio_sm_tx_mmio_words(client, sm, src, chunk_words,
						       max_words);
			if (ret)
				return ret;

			src += chunk_words;
			words_left -= chunk_words;
		}

		dma->head_idx++;
		dma->tail_idx++;
		bytes_left -= slot_chunk;
	}

	return 0;
}

static int rp1_pio_sm_tx_submit_prepared_sg(struct rp1_pio_device *pio,
					    struct dma_info *dma,
					    struct scatterlist *sgl,
					    unsigned int sg_count)
{
	struct platform_device *pdev = pio->pdev;
	struct dma_async_tx_descriptor *desc;
	struct dma_xfer_state *dxs;
	struct device *dev = &pdev->dev;
	struct scatterlist *sg;
	int ret;
	unsigned int i;

	if (!dma->chan || !dma->buf_count || !sg_count)
		return -EINVAL;

	dxs = kmalloc(sizeof(*dxs), GFP_KERNEL);
	if (!dxs)
		return -ENOMEM;

	dxs->dma = dma;
	dxs->callback = NULL;
	dxs->callback_param = NULL;
	dxs->slots_done = sg_count;

	for_each_sg(sgl, sg, sg_count, i)
		dma_sync_single_for_device(dma->alloc_dev ?: dev,
					   sg_dma_address(sg),
					   sg_dma_len(sg), DMA_TO_DEVICE);

	sg_mark_end(&sgl[sg_count - 1]);

	desc = dmaengine_prep_slave_sg(dma->chan, sgl, sg_count, DMA_MEM_TO_DEV,
				       DMA_PREP_INTERRUPT | DMA_CTRL_ACK |
				       DMA_PREP_FENCE);
	if (!desc) {
		dev_err(dev, "DMA preparation failed\n");
		kfree(dxs);
		return -EIO;
	}

	desc->callback = rp1_pio_sm_kernel_dma_callback;
	desc->callback_param = dxs;

	ret = dmaengine_submit(desc);
	if (ret < 0) {
		dev_err(dev, "dmaengine_submit failed (%d)\n", ret);
		kfree(dxs);
		return ret;
	}

	dma->head_idx += sg_count;
	dma_async_issue_pending(dma->chan);

	return 0;
}

static int rp1_pio_sm_tx_wait_dma_idle(struct rp1_pio_device *pio, struct dma_info *dma)
{
	struct device *dev = &pio->pdev->dev;
	struct dma_stream_cyclic_state *state = &dma->stream_cyclic;

	if (state->started) {
		while (atomic_read(&state->completed_periods) !=
		       atomic_read(&state->queued_periods)) {
			if (READ_ONCE(state->paused) &&
			    atomic_read(&state->queued_periods) >
			    atomic_read(&state->completed_periods)) {
				if (dmaengine_resume(dma->chan))
					return -ETIMEDOUT;
				WRITE_ONCE(state->paused, false);
			}

			if (down_timeout(&dma->buf_sem,
					 msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS))) {
				dev_err(dev, "DMA stream drain timed out\n");
				return -ETIMEDOUT;
			}
		}

		if (!READ_ONCE(state->paused) && dmaengine_pause(dma->chan))
			return -ETIMEDOUT;

		WRITE_ONCE(state->paused, true);
		return 0;
	}

	while (dma->head_idx != dma->tail_idx) {
		if (down_timeout(&dma->buf_sem,
				 msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS))) {
			dev_err(dev, "DMA queue drain timed out\n");
			return -ETIMEDOUT;
		}
	}

	if (dma->chan)
		dmaengine_synchronize(dma->chan);

	return 0;
}

static void rp1_pio_sm_dma_free(struct device *dev, struct dma_info *dma)
{
	size_t total_bytes;

	if (dma->chan)
		dmaengine_terminate_sync(dma->chan);

	rp1_pio_tx_user_maps_release(dma);
	rp1_pio_dma_stream_cyclic_reset(dma);

	if (dma->tx_sram_buf_base)
		gen_pool_free(dma->tx_sram_pool,
			      (unsigned long)dma->tx_sram_buf_base,
			      dma->tx_sram_total_size);

	dma->tx_sram_pool = NULL;
	dma->tx_sram_buf_base = NULL;
	dma->tx_sram_buf_base_dma_addr = 0;
	dma->tx_sram_buf_size = 0;
	dma->tx_sram_total_size = 0;

	total_bytes = dma->alloc_buf_size * dma->buf_count;
	if (dma->buf_base)
		dma_free_coherent(dma->alloc_dev ?: dev, total_bytes,
				  dma->buf_base, dma->buf_base_dma_addr);

	dma->buf_base = NULL;
	dma->buf_base_dma_addr = 0;
	dma->alloc_buf_size = 0;
	dma->buf_count = 0;
	dma->head_idx = 0;
	dma->tail_idx = 0;
	rp1_pio_dma_init_bufs(dma->bufs, NULL, 0, 0, 0);
	rp1_pio_dma_init_bufs(dma->tx_sram_bufs, NULL, 0, 0, 0);

	if (dma->chan) {
		dma_release_channel(dma->chan);
		dma->chan = NULL;
	}

	dma->alloc_dev = NULL;
}

static size_t rp1_pio_dma_cyclic_period_bytes(struct dma_info *dma, size_t bytes)
{
	size_t ring_bytes = rp1_pio_dma_tx_ring_slot_bytes(dma) * dma->buf_count;
	size_t period_bytes;

	period_bytes = min_t(size_t, ring_bytes, 4 * PAGE_SIZE);
	period_bytes = round_down(period_bytes, PAGE_SIZE);

	while (period_bytes >= PAGE_SIZE) {
		if ((ring_bytes % period_bytes) == 0 &&
		    (bytes % period_bytes) == 0)
			return period_bytes;

		period_bytes -= PAGE_SIZE;
	}

	return 0;
}

static int rp1_pio_fill_cyclic_period_from_user(struct dma_info *dma,
						unsigned int slot,
						size_t period_bytes,
						const char __user **userbuf,
						size_t *bytes)
{
	size_t copy_bytes = min(*bytes, period_bytes);
	char *dst = rp1_pio_dma_tx_buf_base(dma) + (slot * period_bytes);

	if (copy_from_user(dst, *userbuf, copy_bytes))
		return -EFAULT;

	*userbuf += copy_bytes;
	*bytes -= copy_bytes;

	return 0;
}

static size_t rp1_pio_dma_tx_sram_slot_bytes(struct rp1_pio_device *pio,
					     struct dma_info *dma)
{
	size_t avail_bytes;
	size_t required_slot_bytes;
	size_t slot_bytes;

	if (!rp1_pio_tx_use_sram || !pio->sram_pool || !dma->buf_count)
		return 0;

	required_slot_bytes = rp1_pio_tx_use_cyclic ? dma->alloc_buf_size :
		dma->buf_size;
	avail_bytes = gen_pool_avail(pio->sram_pool) / dma->buf_count;
	if (avail_bytes < required_slot_bytes)
		return 0;

	slot_bytes = required_slot_bytes;

	/*
	 * SRAM is only a win when it preserves the requested ring shape. If the
	 * slot would have to shrink to fit then throughput collapses because the
	 * host has to submit many more DMA segments. Fall back to the coherent
	 * ring in that case.
	 */
	if (rp1_pio_tx_use_cyclic) {
		slot_bytes = round_down(slot_bytes, PAGE_SIZE);
		if (slot_bytes >= 8 * PAGE_SIZE)
			slot_bytes = round_down(slot_bytes, 4 * PAGE_SIZE);
	} else {
		slot_bytes = round_down(slot_bytes, RP1_PIO_DMA_MEM_WIDTH_BYTES);
	}

	return slot_bytes;
}

static void rp1_pio_dma_alloc_tx_sram(struct rp1_pio_device *pio,
				      struct dma_info *dma)
{
	size_t slot_bytes = rp1_pio_dma_tx_sram_slot_bytes(pio, dma);
	size_t total_bytes;
	dma_addr_t dma_addr;
	void *buf_base;

	if (slot_bytes < RP1_PIO_DMA_MEM_WIDTH_BYTES)
		return;

	total_bytes = slot_bytes * dma->buf_count;
	buf_base = gen_pool_dma_alloc_align(pio->sram_pool, total_bytes,
					    &dma_addr,
					    rp1_pio_tx_use_cyclic ? PAGE_SIZE :
					    RP1_PIO_DMA_MEM_WIDTH_BYTES);
	if (!buf_base)
		return;

	dma->tx_sram_pool = pio->sram_pool;
	dma->tx_sram_buf_base = buf_base;
	dma->tx_sram_buf_base_dma_addr = dma_addr;
	dma->tx_sram_buf_size = slot_bytes;
	dma->tx_sram_total_size = total_bytes;
	rp1_pio_dma_init_bufs(dma->tx_sram_bufs, buf_base, dma_addr,
			      slot_bytes, dma->buf_count);
}

static int rp1_pio_sm_config_xfer_internal(struct rp1_pio_client *client, uint sm, uint dir,
					   uint buf_size, uint buf_count)
{
	struct rp1_pio_sm_set_dmactrl_args set_dmactrl_args;
	struct rp1_pio_device *pio = client->pio;
	struct platform_device *pdev = pio->pdev;
	struct device *dev = &pdev->dev;
	struct dma_slave_config config = {};
	struct dma_slave_caps dma_caps = { 0 };
	phys_addr_t fifo_addr;
	struct dma_info *dma;
	uint32_t dma_mask;
	unsigned int alloc_buf_count = buf_count;
	char chan_name[4];
	int ret = 0;

	if (sm >= RP1_PIO_SMS_COUNT || dir >= RP1_PIO_DIR_COUNT)
		return -EINVAL;
	if ((buf_count || buf_size) &&
	    (!buf_size || (buf_size & 3) ||
	     !buf_count || buf_count > DMA_BOUNCE_BUFFER_COUNT))
		return -EINVAL;

	dma_mask = 1 << (sm * 2 + dir);

	dma = &pio->dma_configs[sm][dir];

	mutex_lock(&pio->lock);
	if (pio->claimed_dmas & dma_mask)
		rp1_pio_sm_dma_free(dev, dma);
	pio->claimed_dmas |= dma_mask;
	client->claimed_dmas |= dma_mask;
	mutex_unlock(&pio->lock);

	dma->buf_size = rp1_pio_tx_effective_buf_size(dir, buf_size);
	dma->alloc_buf_size = ROUND_UP(dma->buf_size, PAGE_SIZE);
	dma->head_idx = 0;
	dma->tail_idx = 0;
	sema_init(&dma->buf_sem, 0);
	rp1_pio_dma_init_bufs(dma->bufs, NULL, 0, 0, 0);
	rp1_pio_dma_init_bufs(dma->tx_sram_bufs, NULL, 0, 0, 0);

	if (dir == RP1_PIO_DIR_TO_SM && alloc_buf_count)
		alloc_buf_count = max(alloc_buf_count,
				      min_t(unsigned int, rp1_pio_tx_min_buf_count,
					    DMA_BOUNCE_BUFFER_COUNT));

	/* Allocate and configure a DMA channel */
	/* Careful - each SM FIFO has its own DREQ value */
	chan_name[0] = (dir == RP1_PIO_DIR_TO_SM) ? 't' : 'r';
	chan_name[1] = 'x';
	chan_name[2] = '0' + sm;
	chan_name[3] = '\0';

	dma->chan = dma_request_chan(dev, chan_name);
	if (IS_ERR(dma->chan)) {
		ret = PTR_ERR(dma->chan);
		goto err_unclaim;
	}

	dma->buf_count = alloc_buf_count;
	if (dir == RP1_PIO_DIR_TO_SM)
		rp1_pio_dma_alloc_tx_sram(pio, dma);

	if (!rp1_pio_dma_tx_uses_sram(dma)) {
		dma->alloc_dev = dma->chan->device->dev;
		if (alloc_buf_count) {
			dma->buf_base = dma_alloc_coherent(dma->alloc_dev,
							   dma->alloc_buf_size * alloc_buf_count,
							   &dma->buf_base_dma_addr, GFP_KERNEL);
			if (!dma->buf_base) {
				ret = -ENOMEM;
				goto err_dma_free;
			}
		}

		/* Slice the coherent allocation into logical bounce buffers */
		rp1_pio_dma_init_bufs(dma->bufs, dma->buf_base,
				      dma->buf_base_dma_addr,
				      dma->alloc_buf_size, dma->buf_count);
	}

	rp1_pio_dma_stream_cyclic_init(dma);

	fifo_addr = pio->phys_addr;
	fifo_addr += sm * (RP1_PIO_FIFO_TX1 - RP1_PIO_FIFO_TX0);
	fifo_addr += (dir == RP1_PIO_DIR_TO_SM) ? RP1_PIO_FIFO_TX0 : RP1_PIO_FIFO_RX0;

	config.src_addr_width = DMA_SLAVE_BUSWIDTH_4_BYTES;
	config.dst_addr_width = DMA_SLAVE_BUSWIDTH_4_BYTES;
	config.src_addr = fifo_addr;
	config.dst_addr = fifo_addr;
	config.direction = (dir == RP1_PIO_DIR_TO_SM) ? DMA_MEM_TO_DEV : DMA_DEV_TO_MEM;
	dma_caps.max_burst = 4;
	dma_get_slave_caps(dma->chan, &dma_caps);
	if (!dma_caps.max_burst)
		dma_caps.max_burst = 4;
	if (dir == RP1_PIO_DIR_TO_SM)
		config.dst_maxburst = dma_caps.max_burst;
	else
		config.src_maxburst = dma_caps.max_burst;

	ret = dmaengine_slave_config(dma->chan, &config);
	if (ret)
		goto err_dma_free;

	set_dmactrl_args.sm = sm;
	set_dmactrl_args.is_tx = (dir == RP1_PIO_DIR_TO_SM);
	set_dmactrl_args.rsvd = 0;
	set_dmactrl_args.ctrl = (RP1_PIO_DMACTRL_DEFAULT & ~0x1f) |
				min_t(u32, dma_caps.max_burst, 0x1f);

	ret = rp1_pio_sm_set_dmactrl(client, &set_dmactrl_args);
	if (ret)
		goto err_dma_free;

	return 0;

err_dma_free:
	rp1_pio_sm_dma_free(dev, dma);

err_unclaim:
	mutex_lock(&pio->lock);
	client->claimed_dmas &= ~dma_mask;
	pio->claimed_dmas &= ~dma_mask;
	mutex_unlock(&pio->lock);

	return ret;
}

static int rp1_pio_sm_config_xfer_user(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_config_xfer_args *args = param;

	return rp1_pio_sm_config_xfer_internal(client, args->sm, args->dir,
					       args->buf_size, args->buf_count);
}

static int rp1_pio_sm_config_xfer32_user(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_config_xfer32_args *args = param;

	return rp1_pio_sm_config_xfer_internal(client, args->sm, args->dir,
					       args->buf_size, args->buf_count);
}

static int rp1_pio_sm_tx_user_sg(struct rp1_pio_device *pio, struct dma_info *dma,
				 const void __user *userbuf, size_t bytes)
{
	struct platform_device *pdev = pio->pdev;
	struct dma_async_tx_descriptor *desc;
	struct device *dev = &pdev->dev;
	struct scatterlist sgl[DMA_BOUNCE_BUFFER_COUNT];
	int ret = 0;

	if (!dma->buf_count)
		return -EINVAL;

	/* Clean the slate - we're running synchronously */
	dma->head_idx = 0;
	dma->tail_idx = 0;

	while (bytes > 0) {
		unsigned int batch = 0;

		sg_init_table(sgl, dma->buf_count);

		while (bytes > 0 && batch < dma->buf_count) {
			size_t copy_bytes = rp1_pio_dma_tx_chunk_bytes(dma, bytes);
			struct dma_buf_info *dbi = rp1_pio_dma_tx_buf(dma, batch);

			if (copy_from_user(dbi->buf, userbuf, copy_bytes)) {
				ret = -EFAULT;
				break;
			}

			sg_dma_address(&sgl[batch]) = dbi->dma_addr;
			sg_dma_len(&sgl[batch]) = copy_bytes;
			userbuf += copy_bytes;
			bytes -= copy_bytes;
			batch++;
		}

		if (ret || !batch)
			break;

		sg_mark_end(&sgl[batch - 1]);
		desc = dmaengine_prep_slave_sg(dma->chan, sgl, batch,
					       DMA_MEM_TO_DEV,
					       DMA_PREP_INTERRUPT | DMA_CTRL_ACK |
					       DMA_PREP_FENCE);
		if (!desc) {
			dev_err(dev, "DMA preparation failed\n");
			ret = -EIO;
			break;
		}

		desc->callback = rp1_pio_sm_dma_callback;
		desc->callback_param = dma;

		/* Submit the buffer - the callback will kick the semaphore */
		ret = dmaengine_submit(desc);
		if (ret < 0)
			break;
		ret = 0;

		dma_async_issue_pending(dma->chan);
		if (down_timeout(&dma->buf_sem,
				 msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS))) {
			dev_err(dev, "DMA wait timed out\n");
			ret = -ETIMEDOUT;
			break;
		}
	}

	return ret;
}

static int rp1_pio_sm_tx_user_vec_mmio(struct rp1_pio_client *client, uint sm,
				       const struct rp1_pio_xfer_vec32 *vecs,
				       unsigned int count, size_t total_bytes)
{
	struct rp1_pio_user_vec_cursor cursor = {
		.vecs = vecs,
		.count = count,
	};
	unsigned int max_words = min_t(unsigned int, rp1_pio_tx_batch_mmio_max_words,
				       RP1_PIO_TX_MMIO_MAX_WORDS_CAP);
	u32 *words;
	size_t max_bytes;
	size_t bytes_left = total_bytes;
	unsigned int i;
	int ret;

	if ((total_bytes & 3) || !max_words)
		return -EAGAIN;

	max_bytes = (size_t)max_words * sizeof(*words);
	if (total_bytes > max_bytes &&
	    !(rp1_pio_tx_mmio_blind && rp1_pio_tx_mmio_large))
		return -EAGAIN;

	for (i = 0; i < count; i++) {
		const void __user *userbuf = u64_to_user_ptr(vecs[i].data);

		if (!vecs[i].data_bytes)
			continue;
		if (fault_in_readable(userbuf, vecs[i].data_bytes))
			return -EFAULT;
	}

	words = rp1_pio_client_mmio_words_lock(client, max_words);
	if (!words)
		return -EAGAIN;

	while (bytes_left) {
		size_t chunk_bytes = min(bytes_left, max_bytes);

		ret = rp1_pio_user_vec_copy(words, chunk_bytes, &cursor);
		if (ret)
			goto out_unlock;

		ret = rp1_pio_sm_tx_mmio_words(client, sm, words,
					       chunk_bytes / sizeof(*words),
					       max_words);
		if (ret)
			goto out_unlock;

		bytes_left -= chunk_bytes;
	}

	ret = 0;

out_unlock:
	rp1_pio_client_mmio_words_unlock(client);
	return ret;
}

static int rp1_pio_sm_tx_user_vec_sg(struct rp1_pio_device *pio, struct dma_info *dma,
				     const struct rp1_pio_xfer_vec32 *vecs,
				     unsigned int count)
{
	struct platform_device *pdev = pio->pdev;
	struct dma_async_tx_descriptor *desc;
	struct device *dev = &pdev->dev;
	struct rp1_pio_user_vec_cursor cursor = {
		.vecs = vecs,
		.count = count,
	};
	struct scatterlist sgl[DMA_BOUNCE_BUFFER_COUNT];
	size_t slot_bytes = rp1_pio_dma_tx_slot_bytes(dma);
	int ret = 0;

	if (!dma->buf_count || !slot_bytes)
		return -EINVAL;

	/* Clean the slate - we're running synchronously */
	dma->head_idx = 0;
	dma->tail_idx = 0;

	while (1) {
		unsigned int batch = 0;
		bool drained = false;

		sg_init_table(sgl, dma->buf_count);

		while (batch < dma->buf_count) {
			struct dma_buf_info *dbi = rp1_pio_dma_tx_buf(dma, batch);
			char *dst = dbi->buf;
			size_t filled = 0;

			while (filled < slot_bytes) {
				size_t copy_bytes;
				int adv_ret;

				if (!cursor.bytes_left) {
					adv_ret = rp1_pio_user_vec_cursor_advance(&cursor);
					if (adv_ret == 1) {
						drained = true;
						break;
					}
					if (adv_ret < 0)
						return adv_ret;
				}

				copy_bytes = min(slot_bytes - filled, cursor.bytes_left);
				if (copy_from_user(dst + filled, cursor.src, copy_bytes))
					return -EFAULT;

				filled += copy_bytes;
				cursor.src += copy_bytes;
				cursor.bytes_left -= copy_bytes;
			}

			if (!filled)
				break;

			sg_dma_address(&sgl[batch]) = dbi->dma_addr;
			sg_dma_len(&sgl[batch]) = filled;
			batch++;

			if (drained)
				break;
		}

		if (!batch)
			break;

		sg_mark_end(&sgl[batch - 1]);
		desc = dmaengine_prep_slave_sg(dma->chan, sgl, batch,
					       DMA_MEM_TO_DEV,
					       DMA_PREP_INTERRUPT | DMA_CTRL_ACK |
					       DMA_PREP_FENCE);
		if (!desc) {
			dev_err(dev, "DMA vector preparation failed\n");
			ret = -EIO;
			break;
		}

		desc->callback = rp1_pio_sm_dma_callback;
		desc->callback_param = dma;

		ret = dmaengine_submit(desc);
		if (ret < 0)
			break;
		ret = 0;

		dma_async_issue_pending(dma->chan);
		if (down_timeout(&dma->buf_sem,
				 msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS))) {
			dev_err(dev, "DMA vector wait timed out\n");
			ret = -ETIMEDOUT;
			break;
		}
	}

	return ret;
}

static int rp1_pio_sm_tx_user_vec(struct rp1_pio_client *client, uint sm,
				  struct dma_info *dma,
				  const struct rp1_pio_xfer_vec32 *vecs,
				  unsigned int count, size_t total_bytes)
{
	unsigned int max_words = min_t(unsigned int, rp1_pio_tx_batch_mmio_max_words,
				       RP1_PIO_TX_MMIO_MAX_WORDS_CAP);
	int ret;

	if (total_bytes <= (size_t)max_words * sizeof(u32) ||
	    (rp1_pio_tx_mmio_blind && rp1_pio_tx_mmio_large)) {
		ret = rp1_pio_sm_tx_user_vec_mmio(client, sm, vecs, count,
						  total_bytes);
		if (ret != -EAGAIN)
			return ret;
	}

	ret = rp1_pio_sm_tx_user_vec_direct(client->pio, dma, vecs, count,
					    total_bytes);
	if (ret != -EAGAIN)
		return ret;

	return rp1_pio_sm_tx_user_vec_sg(client->pio, dma, vecs, count);
}

static void rp1_pio_tx_user_map_release(struct dma_user_tx_map *map)
{
	if (map->vaddr) {
		vunmap(map->vaddr);
		map->vaddr = NULL;
	}
	if (map->desc) {
		dmaengine_desc_free(map->desc);
		map->desc = NULL;
	}
	if (map->sgt.sgl)
		dma_unmap_sgtable(map->dev, &map->sgt, DMA_TO_DEVICE, 0);
	if (map->sgt.sgl)
		sg_free_table(&map->sgt);
	if (map->pages)
		unpin_user_pages(map->pages, map->npages);
	kvfree(map->pages);
	if (map->mm)
		mmdrop(map->mm);

	memset(map, 0, sizeof(*map));
}

static int rp1_pio_tx_user_map_ensure_vaddr(struct dma_user_tx_map *map)
{
	if (map->vaddr)
		return 0;
	if (!map->pages || !map->npages)
		return -EINVAL;

	map->vaddr = vmap(map->pages, map->npages, VM_MAP, PAGE_KERNEL);
	if (!map->vaddr)
		return -ENOMEM;

	return 0;
}

static void rp1_pio_tx_user_vec_map_release(struct dma_user_tx_vec_map *map)
{
	if (map->sgt.sgl)
		dma_unmap_sgtable(map->dev, &map->sgt, DMA_TO_DEVICE, 0);
	if (map->sgt.sgl)
		sg_free_table(&map->sgt);
	if (map->pages)
		unpin_user_pages(map->pages, map->npages);
	kvfree(map->pages);
	if (map->mm)
		mmdrop(map->mm);

	memset(map, 0, sizeof(*map));
}

static void rp1_pio_tx_user_maps_release(struct dma_info *dma)
{
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(dma->user_tx_maps); i++)
		if (dma->user_tx_maps[i].sgt.sgl) {
			dma_sync_sgtable_for_cpu(dma->user_tx_maps[i].dev,
						 &dma->user_tx_maps[i].sgt,
						 DMA_TO_DEVICE);
			rp1_pio_tx_user_map_release(&dma->user_tx_maps[i]);
		}
	dma->user_tx_map_next = 0;
}

static bool rp1_pio_tx_user_map_matches(struct dma_user_tx_map *map,
					const void __user *userbuf,
					size_t bytes)
{
	return map->sgt.sgl && map->mm == current->mm &&
	       map->userbuf == userbuf && map->bytes == bytes;
}

static struct dma_user_tx_map *
rp1_pio_tx_user_map_find(struct dma_info *dma, const void __user *userbuf,
			 size_t bytes)
{
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(dma->user_tx_maps); i++) {
		struct dma_user_tx_map *map = &dma->user_tx_maps[i];

		if (rp1_pio_tx_user_map_matches(map, userbuf, bytes))
			return map;
	}

	return NULL;
}

static struct dma_user_tx_map *rp1_pio_tx_user_map_alloc_slot(struct dma_info *dma)
{
	struct dma_user_tx_map *map;

	map = &dma->user_tx_maps[dma->user_tx_map_next++ %
				 ARRAY_SIZE(dma->user_tx_maps)];
	rp1_pio_tx_user_map_release(map);
	return map;
}

static int rp1_pio_tx_user_vec_pages_map(struct dma_info *dma,
					 const struct rp1_pio_xfer_vec32 *vecs,
					 unsigned int count,
					 struct dma_user_tx_vec_map *map)
{
	struct mm_struct *mm = current->mm;
	struct scatterlist *sg;
	struct scatterlist *last = NULL;
	unsigned int total_pages = 0;
	unsigned int page_idx = 0;
	unsigned int i;
	int ret;

	if (!mm)
		return -EAGAIN;

	rp1_pio_tx_user_vec_map_release(map);

	for (i = 0; i < count; i++) {
		const void __user *userbuf = u64_to_user_ptr(vecs[i].data);
		unsigned int offset;
		unsigned int npages;

		if (!vecs[i].data_bytes)
			continue;

		offset = offset_in_page(userbuf);
		npages = DIV_ROUND_UP(offset + vecs[i].data_bytes, PAGE_SIZE);
		if (npages > UINT_MAX - total_pages)
			return -E2BIG;
		total_pages += npages;
	}

	if (!total_pages)
		return -EINVAL;

	map->dev = dma->alloc_dev ?: dma->chan->device->dev;
	mmgrab(mm);
	map->mm = mm;
	map->pages = kvmalloc_array(total_pages, sizeof(*map->pages), GFP_KERNEL);
	if (!map->pages) {
		ret = -ENOMEM;
		goto err_release;
	}

	ret = sg_alloc_table(&map->sgt, total_pages, GFP_KERNEL);
	if (ret)
		goto err_release;

	sg = map->sgt.sgl;

	for (i = 0; i < count; i++) {
		const void __user *userbuf = u64_to_user_ptr(vecs[i].data);
		unsigned long start;
		unsigned int offset;
		unsigned int npages;
		size_t remaining;
		long pinned;
		unsigned int j;

		if (!vecs[i].data_bytes)
			continue;

		offset = offset_in_page(userbuf);
		start = (unsigned long)userbuf & PAGE_MASK;
		npages = DIV_ROUND_UP(offset + vecs[i].data_bytes, PAGE_SIZE);
		remaining = vecs[i].data_bytes;

		pinned = pin_user_pages_fast(start, npages, FOLL_LONGTERM,
					     map->pages + page_idx);
		if (pinned != npages) {
			ret = (pinned < 0) ? (int)pinned : -EFAULT;
			if (pinned > 0)
				map->npages += pinned;
			goto err_release;
		}
		map->npages += npages;

		for (j = 0; j < npages; j++) {
			size_t copy_bytes = min_t(size_t, remaining,
						  PAGE_SIZE - offset);

			sg_set_page(sg, map->pages[page_idx + j], copy_bytes, offset);
			last = sg;
			sg = sg_next(sg);
			remaining -= copy_bytes;
			offset = 0;
		}

		page_idx += npages;
	}

	if (last)
		sg_mark_end(last);

	ret = dma_map_sgtable(map->dev, &map->sgt, DMA_TO_DEVICE, 0);
	if (ret)
		goto err_release;

	return 0;

err_release:
	rp1_pio_tx_user_vec_map_release(map);
	return ret;
}

static int rp1_pio_tx_user_pages_map(struct dma_info *dma,
				     const void __user *userbuf,
				     size_t bytes,
				     struct dma_user_tx_map *map)
{
	unsigned int offset = offset_in_page(userbuf);
	unsigned long start = (unsigned long)userbuf & PAGE_MASK;
	unsigned int npages = DIV_ROUND_UP(offset + bytes, PAGE_SIZE);
	struct mm_struct *mm = current->mm;
	long pinned;
	int ret;

	if (!mm)
		return -EAGAIN;

	rp1_pio_tx_user_map_release(map);

	map->dev = dma->alloc_dev ?: dma->chan->device->dev;
	map->userbuf = userbuf;
	map->bytes = bytes;
	mmgrab(mm);
	map->mm = mm;
	map->pages = kvmalloc_array(npages, sizeof(*map->pages), GFP_KERNEL);
	if (!map->pages) {
		ret = -ENOMEM;
		goto err_release;
	}

	pinned = pin_user_pages_fast(start, npages, FOLL_LONGTERM, map->pages);
	if (pinned != npages) {
		ret = (pinned < 0) ? (int)pinned : -EFAULT;
		if (pinned > 0)
			unpin_user_pages(map->pages, pinned);
		goto err_release;
	}
	map->npages = npages;

	ret = sg_alloc_table_from_pages(&map->sgt, map->pages, npages,
					offset, bytes, GFP_KERNEL);
	if (ret)
		goto err_release;

	ret = dma_map_sgtable(map->dev, &map->sgt, DMA_TO_DEVICE, 0);
	if (ret)
		goto err_release;

	return 0;

err_release:
	rp1_pio_tx_user_map_release(map);
	return ret;
}

static int rp1_pio_sm_tx_user_direct(struct rp1_pio_device *pio, struct dma_info *dma,
				     const void __user *userbuf, size_t bytes)
{
	struct platform_device *pdev = pio->pdev;
	struct dma_async_tx_descriptor *desc;
	struct dma_user_tx_map local_map = { 0 };
	struct dma_user_tx_map *map = &local_map;
	struct dma_user_tx_xfer xfer;
	struct device *dev = &pdev->dev;
	unsigned long timeout;
	bool need_release = true;
	int ret;

	if (!rp1_pio_tx_use_user_pages || !dma->chan)
		return -EAGAIN;

	if (rp1_pio_tx_cache_user_pages) {
		map = rp1_pio_tx_user_map_find(dma, userbuf, bytes);
		if (!map) {
			if (bytes < rp1_pio_tx_user_pages_cache_min_bytes)
				return -EAGAIN;
			map = rp1_pio_tx_user_map_alloc_slot(dma);
			ret = rp1_pio_tx_user_pages_map(dma, userbuf, bytes, map);
			if (ret)
				return ret;
		}
		need_release = false;
	}

	if (need_release) {
		if (bytes < rp1_pio_tx_user_pages_min_bytes)
			return -EAGAIN;
		ret = rp1_pio_tx_user_pages_map(dma, userbuf, bytes, map);
		if (ret)
			return ret;
	} else if (rp1_pio_tx_user_map_matches(map, userbuf, bytes)) {
		dma_sync_sgtable_for_device(map->dev, &map->sgt, DMA_TO_DEVICE);
	}

	init_completion(&xfer.done);

	desc = map->desc;
	if (!desc) {
		desc = dmaengine_prep_slave_sg(dma->chan, map->sgt.sgl, map->sgt.nents,
					       DMA_MEM_TO_DEV,
					       DMA_PREP_INTERRUPT | DMA_CTRL_ACK |
					       DMA_PREP_FENCE);
		if (!desc) {
			dev_err(dev, "DMA user-pages preparation failed\n");
			ret = -EIO;
			goto out_release;
		}

		if (rp1_pio_tx_reuse_desc && !need_release) {
			ret = dmaengine_desc_set_reuse(desc);
			if (!ret)
				map->desc = desc;
			else if (ret != -EPERM)
				dev_dbg(dev, "DMA descriptor reuse unavailable (%d)\n",
					ret);
		}
	}

	desc->callback = rp1_pio_sm_tx_user_pages_callback;
	desc->callback_param = &xfer;

	ret = dmaengine_submit(desc);
	if (ret < 0) {
		dev_err(dev, "dmaengine_submit failed (%d)\n", ret);
		if (map->desc == desc) {
			dmaengine_desc_free(desc);
			map->desc = NULL;
		}
		goto out_release;
	}

	dma_async_issue_pending(dma->chan);
	timeout = wait_for_completion_timeout(&xfer.done,
					      msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS));
	if (!timeout) {
		dev_err(dev, "DMA user-pages wait timed out\n");
		dmaengine_terminate_sync(dma->chan);
		ret = -ETIMEDOUT;
		goto out_release;
	}

	ret = 0;

out_release:
	if (map->sgt.sgl && !(rp1_pio_tx_skip_cpu_sync && !need_release))
		dma_sync_sgtable_for_cpu(map->dev, &map->sgt, DMA_TO_DEVICE);
	if (need_release)
		rp1_pio_tx_user_map_release(map);
	return ret;
}

static int rp1_pio_sm_tx_user_mmio_mapped(struct rp1_pio_client *client, uint sm,
					  struct dma_info *dma,
					  const void __user *userbuf,
					  size_t bytes,
					  unsigned int max_words)
{
	struct dma_user_tx_map *map;
	const u32 *src;
	size_t bytes_left = bytes;
	int ret;

	if (!rp1_pio_tx_use_mmio || !rp1_pio_tx_mmio_user_pages ||
	    !rp1_pio_tx_cache_user_pages || !rp1_pio_tx_use_user_pages ||
	    !client->pio->membase || !bytes || (bytes & 3) ||
	    !IS_ALIGNED((uintptr_t)userbuf, sizeof(u32)))
		return -EAGAIN;

	max_words = min_t(unsigned int, max_words, RP1_PIO_TX_MMIO_MAX_WORDS_CAP);
	if (!max_words || bytes < rp1_pio_tx_mmio_user_pages_min_bytes)
		return -EAGAIN;

	map = rp1_pio_tx_user_map_find(dma, userbuf, bytes);
	if (!map) {
		size_t cache_min = max_t(size_t, rp1_pio_tx_user_pages_cache_min_bytes,
					 rp1_pio_tx_mmio_user_pages_min_bytes);

		if (bytes < cache_min)
			return -EAGAIN;

		map = rp1_pio_tx_user_map_alloc_slot(dma);
		ret = rp1_pio_tx_user_pages_map(dma, userbuf, bytes, map);
		if (ret)
			return ret;
	}

	ret = rp1_pio_tx_user_map_ensure_vaddr(map);
	if (ret) {
		rp1_pio_tx_user_map_release(map);
		return ret;
	}

	src = (const u32 *)((const char *)map->vaddr + offset_in_page(userbuf));
	while (bytes_left) {
		size_t chunk_words = min_t(size_t, bytes_left / sizeof(*src), max_words);

		ret = rp1_pio_sm_tx_mmio_words(client, sm, src, chunk_words,
					       max_words);
		if (ret)
			return ret;

		src += chunk_words;
		bytes_left -= chunk_words * sizeof(*src);
	}

	return 0;
}

static int rp1_pio_sm_tx_user_vec_direct(struct rp1_pio_device *pio,
					 struct dma_info *dma,
					 const struct rp1_pio_xfer_vec32 *vecs,
					 unsigned int count,
					 size_t total_bytes)
{
	struct platform_device *pdev = pio->pdev;
	struct dma_async_tx_descriptor *desc;
	struct dma_user_tx_vec_map map = { 0 };
	struct dma_user_tx_xfer xfer;
	struct device *dev = &pdev->dev;
	unsigned long timeout;
	size_t avg_bytes;
	int ret;

	if (!rp1_pio_tx_use_user_pages ||
	    !rp1_pio_tx_use_user_pages_vec ||
	    total_bytes < rp1_pio_tx_user_pages_min_bytes ||
	    !dma->chan)
		return -EAGAIN;

	/*
	 * Per-fragment page pinning only wins once the individual fragments are
	 * large enough to amortize the setup cost.
	 */
	avg_bytes = total_bytes / count;
	if (avg_bytes < PAGE_SIZE)
		return -EAGAIN;

	ret = rp1_pio_tx_user_vec_pages_map(dma, vecs, count, &map);
	if (ret)
		return ret;

	init_completion(&xfer.done);

	desc = dmaengine_prep_slave_sg(dma->chan, map.sgt.sgl, map.sgt.nents,
				       DMA_MEM_TO_DEV,
				       DMA_PREP_INTERRUPT | DMA_CTRL_ACK |
				       DMA_PREP_FENCE);
	if (!desc) {
		dev_err(dev, "DMA vector user-pages preparation failed\n");
		ret = -EIO;
		goto out_release;
	}

	desc->callback = rp1_pio_sm_tx_user_pages_callback;
	desc->callback_param = &xfer;

	ret = dmaengine_submit(desc);
	if (ret < 0) {
		dev_err(dev, "dmaengine_submit failed (%d)\n", ret);
		goto out_release;
	}

	dma_async_issue_pending(dma->chan);
	timeout = wait_for_completion_timeout(&xfer.done,
					      msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS));
	if (!timeout) {
		dev_err(dev, "DMA vector user-pages wait timed out\n");
		dmaengine_terminate_sync(dma->chan);
		ret = -ETIMEDOUT;
		goto out_release;
	}

	ret = 0;

out_release:
	if (map.sgt.sgl)
		dma_sync_sgtable_for_cpu(map.dev, &map.sgt, DMA_TO_DEVICE);
	rp1_pio_tx_user_vec_map_release(&map);
	return ret;
}

static int rp1_pio_sm_tx_user_cyclic(struct rp1_pio_device *pio,
				     struct dma_info *dma,
				     const void __user *userbuf,
				     size_t bytes)
{
	struct platform_device *pdev = pio->pdev;
	struct dma_async_tx_descriptor *desc;
	struct dma_cyclic_tx_state *state;
	struct device *dev = &pdev->dev;
	const char __user *src = userbuf;
	size_t period_bytes;
	size_t ring_bytes = rp1_pio_dma_tx_ring_slot_bytes(dma) * dma->buf_count;
	unsigned int active_periods;
	unsigned int completed = 0;
	unsigned int loaded = 0;
	unsigned int total_periods;
	int ret = 0;
	unsigned int i;

	if (!rp1_pio_dma_tx_buf_base(dma) || dma->buf_count == 0)
		return -EAGAIN;

	period_bytes = rp1_pio_dma_cyclic_period_bytes(dma, bytes);
	if (!period_bytes)
		return -EAGAIN;

	active_periods = ring_bytes / period_bytes;
	total_periods = DIV_ROUND_UP(bytes, period_bytes);
	active_periods = min(active_periods, total_periods);

	if (active_periods < 2)
		return -EAGAIN;

	sema_init(&dma->buf_sem, 0);
	dma->head_idx = 0;
	dma->tail_idx = 0;

	state = kzalloc(sizeof(*state), GFP_KERNEL);
	if (!state)
		return -ENOMEM;

	state->dma = dma;
	state->total_periods = total_periods;
	atomic_set(&state->completed_periods, 0);

	for (i = 0; i < active_periods; i++) {
		ret = rp1_pio_fill_cyclic_period_from_user(dma, i, period_bytes,
							   &src, &bytes);
		if (ret)
			goto err_free_state;

		loaded++;
	}

	desc = dmaengine_prep_dma_cyclic(dma->chan,
					 rp1_pio_dma_tx_buf_base_dma_addr(dma),
					 active_periods * period_bytes,
					 period_bytes, DMA_MEM_TO_DEV,
					 DMA_PREP_INTERRUPT | DMA_CTRL_ACK);
	if (!desc) {
		dev_err(dev, "DMA cyclic preparation failed\n");
		ret = -EIO;
		goto err_free_state;
	}

	desc->callback = rp1_pio_sm_tx_cyclic_callback;
	desc->callback_param = state;

	ret = dmaengine_submit(desc);
	if (ret < 0) {
		dev_err(dev, "dmaengine_submit failed (%d)\n", ret);
		goto err_free_state;
	}

	dma_async_issue_pending(dma->chan);

	while (completed < total_periods) {
		if (down_timeout(&dma->buf_sem,
				 msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS))) {
			dev_err(dev, "DMA cyclic wait timed out\n");
			ret = -ETIMEDOUT;
			goto err_terminate;
		}

		while (completed < atomic_read(&state->completed_periods)) {
			unsigned int slot = completed % active_periods;

			if (loaded < total_periods) {
				ret = rp1_pio_fill_cyclic_period_from_user(dma, slot,
									   period_bytes,
									   &src, &bytes);
				if (ret)
					goto err_terminate;

				loaded++;
			}

			completed++;
		}
	}

	dmaengine_synchronize(dma->chan);
	kfree(state);

	return 0;

err_terminate:
	dmaengine_terminate_sync(dma->chan);
err_free_state:
	kfree(state);
	return ret;
}

static int rp1_pio_sm_rx_user(struct rp1_pio_device *pio, struct dma_info *dma,
			      void __user *userbuf, size_t bytes)
{
	struct platform_device *pdev = pio->pdev;
	struct dma_async_tx_descriptor *desc;
	struct device *dev = &pdev->dev;
	struct scatterlist sgl[DMA_BOUNCE_BUFFER_COUNT];
	int ret = 0;

	if (!dma->buf_count)
		return -EINVAL;

	/* Clean the slate - we're running synchronously */
	dma->head_idx = 0;
	dma->tail_idx = 0;

	while (bytes > 0) {
		unsigned int batch = 0;
		unsigned int i;

		sg_init_table(sgl, dma->buf_count);

		while (bytes > 0 && batch < dma->buf_count) {
			size_t copy_bytes = min(bytes, dma->buf_size);

			sg_dma_address(&sgl[batch]) = dma->bufs[batch].dma_addr;
			sg_dma_len(&sgl[batch]) = copy_bytes;
			bytes -= copy_bytes;
			batch++;
		}

		if (!batch)
			break;

		sg_mark_end(&sgl[batch - 1]);
		desc = dmaengine_prep_slave_sg(dma->chan, sgl, batch,
					       DMA_DEV_TO_MEM,
					       DMA_PREP_INTERRUPT | DMA_CTRL_ACK |
					       DMA_PREP_FENCE);
		if (!desc) {
			dev_err(dev, "DMA preparation failed\n");
			ret = -EIO;
			break;
		}

		desc->callback = rp1_pio_sm_dma_callback;
		desc->callback_param = dma;

		ret = dmaengine_submit(desc);
		if (ret < 0)
			break;

		dma_async_issue_pending(dma->chan);
		if (down_timeout(&dma->buf_sem,
				 msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS))) {
			dev_err(dev, "DMA wait timed out\n");
			ret = -ETIMEDOUT;
			break;
		}

		for (i = 0; i < batch; i++) {
			if (copy_to_user(userbuf, dma->bufs[i].buf, sg_dma_len(&sgl[i]))) {
				ret = -EFAULT;
				break;
			}
			userbuf += sg_dma_len(&sgl[i]);
		}

		if (ret)
			break;
	}

	return ret;
}

static int rp1_pio_tx_flush_pending_locked(struct rp1_pio_client *client)
{
	struct dma_info *dma;
	uint16_t sm;

	if (!client->stream_pending_bytes)
		return 0;

	sm = client->stream_pending_sm;
	if (sm >= RP1_PIO_SMS_COUNT)
		return -EINVAL;

	dma = &client->pio->dma_configs[sm][RP1_PIO_DIR_TO_SM];
	return rp1_pio_stream_flush_pending_locked(client, sm, dma);
}

static int rp1_pio_tx_prepare_ioctl_coalesce_locked(struct rp1_pio_client *client,
						    uint16_t sm,
						    struct dma_info *dma,
						    size_t bytes,
						    size_t threshold)
{
	size_t pending_capacity = rp1_pio_stream_pending_capacity(client, dma);

	if (!client->stream_pending_bytes)
		return 0;

	if (client->stream_pending_sm != sm ||
	    !threshold ||
	    client->stream_pending_bytes >= threshold ||
	    client->stream_pending_bytes + bytes > pending_capacity)
		return rp1_pio_tx_flush_pending_locked(client);

	return 0;
}

static int rp1_pio_tx_append_pending_user_locked(struct rp1_pio_client *client,
						 uint16_t sm,
						 const void __user *userbuf,
						 size_t bytes)
{
	char *dst = (char *)client->stream_pending_words + client->stream_pending_bytes;

	if (copy_from_user(dst, userbuf, bytes))
		return -EFAULT;

	client->stream_pending_sm = sm;
	client->stream_pending_bytes += bytes;
	return 0;
}

static int rp1_pio_sm_xfer_data32_user(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_xfer_data32_args *args = param;
	struct rp1_pio_device *pio = client->pio;
	struct dma_info *dma;

	if (args->sm >= RP1_PIO_SMS_COUNT || args->dir >= RP1_PIO_DIR_COUNT ||
	    !args->data_bytes || !args->data)
		return -EINVAL;
	if (args->dir == RP1_PIO_DIR_TO_SM && READ_ONCE(client->stream_tx_bound) &&
	    READ_ONCE(client->stream_tx_sm) == args->sm)
		return -EBUSY;

	dma = &pio->dma_configs[args->sm][args->dir];

	if (args->dir == RP1_PIO_DIR_TO_SM) {
		size_t pending_capacity = 0;
		size_t threshold = 0;
		bool can_coalesce = false;
		int ret;

		if (!READ_ONCE(client->stream_tx_bound) &&
		    (rp1_pio_tx_ioctl_coalesce_bytes || client->stream_pending_bytes)) {
			mutex_lock(&client->stream_lock);
			pending_capacity = rp1_pio_stream_pending_capacity(client, dma);
			threshold = min_t(size_t, rp1_pio_tx_ioctl_coalesce_bytes,
					  pending_capacity);
			ret = rp1_pio_tx_prepare_ioctl_coalesce_locked(client, args->sm, dma,
						       args->data_bytes, threshold);
			if (!ret && threshold && args->data_bytes < threshold &&
			    args->data_bytes <= pending_capacity &&
			    client->stream_pending_bytes + args->data_bytes <= pending_capacity) {
				ret = rp1_pio_tx_append_pending_user_locked(client, args->sm,
								    args->data,
								    args->data_bytes);
				can_coalesce = !ret;
			}
			mutex_unlock(&client->stream_lock);
			if (ret)
				return ret;
			if (can_coalesce)
				return 0;
		}

		ret = rp1_pio_sm_tx_user_mmio_mapped(client, args->sm, dma,
						     args->data, args->data_bytes,
						     rp1_pio_tx_mmio_max_words);
		if (ret != -EAGAIN)
			return ret;

		ret = rp1_pio_sm_tx_user_mmio(client, args->sm, args->data,
					      args->data_bytes);
		if (ret != -EAGAIN)
			return ret;

		ret = rp1_pio_sm_tx_user_direct(pio, dma, args->data,
						args->data_bytes);
		if (ret != -EAGAIN)
			return ret;

		if (rp1_pio_tx_use_cyclic) {
			ret = rp1_pio_sm_tx_user_cyclic(pio, dma, args->data,
							args->data_bytes);

			if (ret != -EAGAIN)
				return ret;
		}

		return rp1_pio_sm_tx_user_sg(pio, dma, args->data,
					     args->data_bytes);
	}

	return rp1_pio_sm_rx_user(pio, dma, args->data, args->data_bytes);
}

static int rp1_pio_sm_xfer_data32v_user(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_xfer_data32v_args *args = param;
	struct rp1_pio_device *pio = client->pio;
	struct rp1_pio_xfer_vec32 stack_vecs[RP1_PIO_XFER_VEC_STACK_COUNT];
	struct rp1_pio_xfer_vec32 *vecs = NULL;
	struct rp1_pio_sm_xfer_data32_args args32;
	const void __user *contig_userbuf = NULL;
	struct dma_info *dma;
	size_t total_bytes = 0;
	size_t vec_bytes;
	unsigned int i;
	bool vecs_locked = false;
	int ret = 0;

	if (args->sm >= RP1_PIO_SMS_COUNT || args->dir >= RP1_PIO_DIR_COUNT ||
	    !args->count || !args->vectors)
		return -EINVAL;
	if (args->dir == RP1_PIO_DIR_TO_SM && READ_ONCE(client->stream_tx_bound) &&
	    READ_ONCE(client->stream_tx_sm) == args->sm)
		return -EBUSY;
	if (args->count > RP1_PIO_XFER_VEC_MAX_COUNT)
		return -E2BIG;

	vec_bytes = args->count * sizeof(*vecs);
	if (args->count <= RP1_PIO_XFER_VEC_STACK_COUNT) {
		vecs = stack_vecs;
	} else {
		vecs = rp1_pio_client_xfer_vecs_lock(client, args->count);
		if (IS_ERR(vecs))
			return PTR_ERR(vecs);
		vecs_locked = true;
	}

	if (copy_from_user(vecs, u64_to_user_ptr(args->vectors), vec_bytes)) {
		ret = -EFAULT;
		goto out;
	}

	for (i = 0; i < args->count; i++) {
		if (vecs[i].reserved) {
			ret = -EINVAL;
			goto out;
		}
		if (!vecs[i].data_bytes)
			continue;
		if (!vecs[i].data) {
			ret = -EINVAL;
			goto out;
		}
		if (args->dir == RP1_PIO_DIR_TO_SM && (vecs[i].data_bytes & 3)) {
			ret = -EINVAL;
			goto out;
		}
		if (vecs[i].data_bytes > SIZE_MAX - total_bytes) {
			ret = -E2BIG;
			goto out;
		}
		total_bytes += vecs[i].data_bytes;
	}

	if (!total_bytes) {
		ret = -EINVAL;
		goto out;
	}

	if (args->count == 1) {
		args32.sm = args->sm;
		args32.dir = args->dir;
		args32.data_bytes = vecs[0].data_bytes;
		args32.data = u64_to_user_ptr(vecs[0].data);
		ret = rp1_pio_sm_xfer_data32_user(client, &args32);
		goto out;
	}

	if (args->dir != RP1_PIO_DIR_TO_SM) {
		for (i = 0; i < args->count; i++) {
			if (!vecs[i].data_bytes)
				continue;
			args32.sm = args->sm;
			args32.dir = args->dir;
			args32.data_bytes = vecs[i].data_bytes;
			args32.data = u64_to_user_ptr(vecs[i].data);
			ret = rp1_pio_sm_xfer_data32_user(client, &args32);
			if (ret)
				goto out;
		}
		goto out;
	}

	if (rp1_pio_tx_user_vec_contiguous(vecs, args->count, &contig_userbuf,
					   &total_bytes)) {
		args32.sm = args->sm;
		args32.dir = args->dir;
		args32.data_bytes = total_bytes;
		args32.data = (void __user *)contig_userbuf;
		ret = rp1_pio_sm_xfer_data32_user(client, &args32);
		goto out;
	}

	dma = &pio->dma_configs[args->sm][args->dir];
	ret = rp1_pio_sm_tx_user_vec(client, args->sm, dma, vecs,
				     args->count, total_bytes);

out:
	if (vecs_locked)
		rp1_pio_client_xfer_vecs_unlock(client);
	return ret;
}

static int rp1_pio_sm_xfer_data_user(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_xfer_data_args *args = param;
	struct rp1_pio_sm_xfer_data32_args args32;

	args32.sm = args->sm;
	args32.dir = args->dir;
	args32.data_bytes = args->data_bytes;
	args32.data = args->data;

	return rp1_pio_sm_xfer_data32_user(client, &args32);
}

static int rp1_pio_sm_tx_sync_locked(struct rp1_pio_client *client, uint16_t sm,
				     uint32_t flags)
{
	struct rp1_pio_sm_clear_fifos_args drain_args = { .sm = sm };
	struct dma_info *dma;
	int ret;

	if (sm >= RP1_PIO_SMS_COUNT)
		return -EINVAL;
	if (!(client->claimed_sms & BIT(sm)))
		return -EPERM;

	dma = &client->pio->dma_configs[sm][RP1_PIO_DIR_TO_SM];
	if (client->stream_pending_bytes && client->stream_pending_sm == sm) {
		ret = rp1_pio_stream_flush_pending_locked(client, sm, dma);
		if (ret)
			return ret;
	}

	if ((flags & RP1_PIO_TX_SYNC_DRAIN_FIFO) && client->pio->membase) {
		io_stop_wc();
		if (rp1_pio_tx_sync_mmio_read_flush)
			(void)readl(rp1_pio_sm_fifo_addr(client->pio, sm,
							 RP1_PIO_DIR_TO_SM));
	}

	if ((flags & RP1_PIO_TX_SYNC_WAIT_DMA) && dma->chan) {
		ret = rp1_pio_sm_tx_wait_dma_idle(client->pio, dma);
		if (ret)
			return ret;
	}

	if (flags & RP1_PIO_TX_SYNC_DRAIN_FIFO) {
		ret = rp1_pio_sm_drain_tx(client, &drain_args);
		if (ret)
			return ret;
	}

	return 0;
}

static int rp1_pio_sm_set_stream_user(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_set_stream_args *args = param;
	struct dma_info *dma;
	int ret = 0;

	if (args->reserved)
		return -EINVAL;

	mutex_lock(&client->stream_lock);

	if (client->stream_pending_bytes) {
		ret = rp1_pio_tx_flush_pending_locked(client);
		if (ret)
			goto out_unlock;
	}

	if (!args->enable) {
		if (client->stream_tx_bound) {
			dma = &client->pio->dma_configs[client->stream_tx_sm][RP1_PIO_DIR_TO_SM];
			ret = rp1_pio_sm_tx_sync_locked(client, client->stream_tx_sm,
							RP1_PIO_TX_SYNC_WAIT_DMA |
							RP1_PIO_TX_SYNC_DRAIN_FIFO);
			if (!ret) {
				rp1_pio_dma_stream_cyclic_stop(dma);
				rp1_pio_dma_stream_cyclic_init(dma);
				client->stream_tx_bound = false;
			}
		}
		goto out_unlock;
	}

	if (args->sm >= RP1_PIO_SMS_COUNT || args->dir != RP1_PIO_DIR_TO_SM) {
		ret = -EINVAL;
		goto out_unlock;
	}

	if (!(client->claimed_sms & BIT(args->sm))) {
		ret = -EPERM;
		goto out_unlock;
	}

	dma = &client->pio->dma_configs[args->sm][RP1_PIO_DIR_TO_SM];
	if (!dma->chan || !dma->buf_count) {
		ret = -EINVAL;
		goto out_unlock;
	}

	if (client->stream_tx_bound && client->stream_tx_sm != args->sm) {
		struct dma_info *old_dma =
			&client->pio->dma_configs[client->stream_tx_sm][RP1_PIO_DIR_TO_SM];

		ret = rp1_pio_sm_tx_sync_locked(client, client->stream_tx_sm,
						RP1_PIO_TX_SYNC_WAIT_DMA |
						RP1_PIO_TX_SYNC_DRAIN_FIFO);
		if (ret)
			goto out_unlock;
		rp1_pio_dma_stream_cyclic_stop(old_dma);
		rp1_pio_dma_stream_cyclic_init(old_dma);
	}

	client->stream_tx_sm = args->sm;
	client->stream_tx_bound = true;
	dma->head_idx = 0;
	dma->tail_idx = 0;
	sema_init(&dma->buf_sem, 0);
	rp1_pio_dma_stream_cyclic_init(dma);

out_unlock:
	mutex_unlock(&client->stream_lock);
	return ret;
}

static int rp1_pio_sm_tx_sync_user(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_tx_sync_args *args = param;
	uint32_t flags = args->flags;
	int ret;

	if (args->reserved)
		return -EINVAL;
	if (!flags)
		flags = RP1_PIO_TX_SYNC_WAIT_DMA | RP1_PIO_TX_SYNC_DRAIN_FIFO;

	mutex_lock(&client->stream_lock);
	ret = rp1_pio_sm_tx_sync_locked(client, args->sm, flags);
	mutex_unlock(&client->stream_lock);

	return ret;
}

static int rp1_pio_sm_get_stream_info_user(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_stream_info_args *args = param;
	struct dma_info *dma;

	if (args->sm >= RP1_PIO_SMS_COUNT)
		return -EINVAL;
	if (!(client->claimed_sms & BIT(args->sm)))
		return -EPERM;

	dma = &client->pio->dma_configs[args->sm][RP1_PIO_DIR_TO_SM];
	if (!dma->chan || !dma->buf_count || !dma->buf_base)
		return -EINVAL;

	if (rp1_pio_dma_stream_cyclic_enabled(dma)) {
		args->slot_bytes = dma->stream_cyclic.period_bytes;
		args->slot_stride = dma->stream_cyclic.period_bytes;
		args->slot_count = dma->stream_cyclic.period_count;
		args->mmap_bytes = args->slot_stride * args->slot_count;
	} else {
		args->slot_bytes = rp1_pio_dma_tx_slot_bytes(dma);
		args->slot_stride = rp1_pio_dma_tx_ring_slot_bytes(dma);
		args->slot_count = dma->buf_count;
		args->mmap_bytes = args->slot_stride * args->slot_count;
	}

	return sizeof(*args);
}

static int rp1_pio_sm_get_fifo_map_info_user(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_fifo_map_info_args *args = param;

	if (args->sm >= RP1_PIO_SMS_COUNT || args->dir >= RP1_PIO_DIR_COUNT ||
	    args->reserved)
		return -EINVAL;
	if (!(client->claimed_sms & BIT(args->sm)))
		return -EPERM;
	if (!client->pio->membase)
		return -EOPNOTSUPP;

	args->mmap_offset = RP1_PIO_FILE_MMAP_FIFO_PGOFF * PAGE_SIZE;
	args->mmap_wc_offset = RP1_PIO_FILE_MMAP_FIFO_WC_PGOFF * PAGE_SIZE;
	args->mmap_bytes = PAGE_SIZE;
	args->fifo_offset = rp1_pio_sm_fifo_offset(args->sm, args->dir);

	return sizeof(*args);
}

static int rp1_pio_sm_stream_commit_user(struct rp1_pio_client *client, void *param)
{
	struct rp1_pio_sm_stream_commit_args *args = param;
	struct dma_info *dma;
	size_t bytes;
	int ret = 0;

	if (args->sm >= RP1_PIO_SMS_COUNT || !args->data_bytes ||
	    (args->data_bytes & 3))
		return -EINVAL;

	mutex_lock(&client->stream_lock);

	if (!client->stream_tx_bound || client->stream_tx_sm != args->sm) {
		ret = -EINVAL;
		goto out_unlock;
	}

	dma = &client->pio->dma_configs[args->sm][RP1_PIO_DIR_TO_SM];
	if (!dma->chan || !dma->buf_count || !dma->buf_base) {
		ret = -EINVAL;
		goto out_unlock;
	}

	if (rp1_pio_dma_stream_cyclic_enabled(dma)) {
		struct dma_stream_cyclic_state *state = &dma->stream_cyclic;
		unsigned int periods_needed;
		unsigned int queued;

		if (args->data_bytes % state->period_bytes) {
			ret = -EINVAL;
			goto out_unlock;
		}

		periods_needed = args->data_bytes / state->period_bytes;
		if (!periods_needed || periods_needed > state->period_count) {
			ret = -EINVAL;
			goto out_unlock;
		}

		while (rp1_pio_dma_stream_cyclic_free_periods(dma) < periods_needed) {
			if (down_timeout(&dma->buf_sem,
					 msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS))) {
				ret = -ETIMEDOUT;
				goto out_unlock;
			}
		}

		queued = atomic_read(&state->queued_periods);
		smp_wmb();
		atomic_set(&state->queued_periods, queued + periods_needed);

		ret = rp1_pio_dma_stream_cyclic_start(client->pio, dma);
		if (ret)
			atomic_sub(periods_needed, &state->queued_periods);
		else if (READ_ONCE(state->paused) &&
			 atomic_read(&state->queued_periods) >
			 atomic_read(&state->completed_periods)) {
			ret = dmaengine_resume(dma->chan);
			if (ret)
				atomic_sub(periods_needed, &state->queued_periods);
			else
				WRITE_ONCE(state->paused, false);
		}
		goto out_unlock;
	}

	bytes = args->data_bytes;
	ret = rp1_pio_sm_tx_mmio_prepared_buf(client, args->sm, dma, bytes);
	if (!ret)
		goto out_unlock;
	if (ret != -EAGAIN)
		goto out_unlock;

	while (bytes) {
		size_t chunk = rp1_pio_dma_tx_chunk_bytes(dma, bytes);

		ret = rp1_pio_dma_tx_wait_slot(client->pio, dma);
		if (ret)
			goto out_unlock;

		/*
		 * The userspace stream ring maps the driver's internal DMA
		 * buffers directly, so submitting the current slot can skip the
		 * normal copy-to-bounce-buffer path entirely.
		 */
		ret = rp1_pio_sm_tx_submit_prepared_buf(client->pio, dma, chunk);
		if (ret)
			goto out_unlock;

		bytes -= chunk;
	}

out_unlock:
	mutex_unlock(&client->stream_lock);
	return ret;
}

int rp1_pio_sm_config_xfer(struct rp1_pio_client *client, uint sm, uint dir,
			      uint buf_size, uint buf_count)
{
	return rp1_pio_sm_config_xfer_internal(client, sm, dir, buf_size, buf_count);
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_config_xfer);

int rp1_pio_sm_xfer_data(struct rp1_pio_client *client, uint sm, uint dir,
				    uint data_bytes, void *data, dma_addr_t dma_addr,
				    void (*callback)(void *param), void *param)
{
	struct rp1_pio_device *pio = client->pio;
	struct platform_device *pdev = pio->pdev;
	struct dma_async_tx_descriptor *desc;
	struct dma_xfer_state *dxs = NULL;
	struct device *dev = &pdev->dev;
	struct dma_buf_info *dbi = NULL;
	struct scatterlist sg;
	struct dma_info *dma;
	bool using_internal_buf = !dma_addr;
	int ret = 0;

	if (sm >= RP1_PIO_SMS_COUNT || dir >= RP1_PIO_DIR_COUNT)
		return -EINVAL;

	dma = &pio->dma_configs[sm][dir];

	if (dir == PIO_DIR_TO_SM && data && !(data_bytes & 3) &&
	    !dma_addr && !callback) {
		ret = rp1_pio_sm_tx_mmio(client, sm, data,
					 data_bytes / sizeof(u32));
		if (ret != -EAGAIN)
			return ret;
	}

	if (using_internal_buf) {
		if (!dma->buf_count ||
		    data_bytes > ((dir == PIO_DIR_TO_SM) ?
				  rp1_pio_dma_tx_slot_bytes(dma) :
				  dma->buf_size))
			return -EINVAL;

		dxs = kmalloc(sizeof(*dxs), GFP_KERNEL);
		if (!dxs)
			return -ENOMEM;

		dxs->dma = dma;
		dxs->callback = callback;
		dxs->callback_param = param;
		callback = rp1_pio_sm_kernel_dma_callback;
		param = dxs;

		/* Grab a dma buffer */
		if (dma->head_idx - dma->tail_idx == dma->buf_count) {
			if (down_timeout(&dma->buf_sem,
					 msecs_to_jiffies(RP1_PIO_DMA_WAIT_TIMEOUT_MS))) {
				dev_err(dev, "DMA wait timed out\n");
				ret = -ETIMEDOUT;
				goto err_free_dxs;
			}
		}

		if (dir == PIO_DIR_TO_SM)
			dbi = rp1_pio_dma_tx_buf(dma, dma->head_idx % dma->buf_count);
		else
			dbi = &dma->bufs[dma->head_idx % dma->buf_count];
		dma_addr = dbi->dma_addr;

		if (dir == PIO_DIR_TO_SM)
			memcpy(dbi->buf, data, data_bytes);
	}

	sg_init_table(&sg, 1);
	sg_dma_address(&sg) = dma_addr;
	sg_dma_len(&sg) = data_bytes;

	desc = dmaengine_prep_slave_sg(dma->chan, &sg, 1,
					   (dir == PIO_DIR_TO_SM) ? DMA_MEM_TO_DEV : DMA_DEV_TO_MEM,
					   DMA_PREP_INTERRUPT | DMA_CTRL_ACK |
					   DMA_PREP_FENCE);
	if (!desc) {
		dev_err(dev, "DMA preparation failed\n");
		ret = -EIO;
		goto err_free_dxs;
	}

	desc->callback = callback;
	desc->callback_param = param;

	ret = dmaengine_submit(desc);
	if (ret < 0) {
		dev_err(dev, "dmaengine_submit failed (%d)\n", ret);
		goto err_free_dxs;
	}

	if (using_internal_buf)
		dma->head_idx++;
	dma_async_issue_pending(dma->chan);

	return 0;

err_free_dxs:
	kfree(dxs);
	return ret;
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_xfer_data);

struct device *rp1_pio_sm_get_dma_device(struct rp1_pio_client *client, uint sm, uint dir)
{
	struct dma_info *dma;

	if (!client || sm >= RP1_PIO_SMS_COUNT || dir >= RP1_PIO_DIR_COUNT)
		return NULL;

	dma = &client->pio->dma_configs[sm][dir];
	if (dma->alloc_dev)
		return dma->alloc_dev;
	if (dma->chan)
		return dma->chan->device->dev;

	return NULL;
}
EXPORT_SYMBOL_GPL(rp1_pio_sm_get_dma_device);

struct handler_info {
	const char *name;
	int (*func)(struct rp1_pio_client *client, void *param);
	int argsize;
} ioctl_handlers[] = {
	HANDLER(SM_CONFIG_XFER, sm_config_xfer_user),
	HANDLER(SM_XFER_DATA, sm_xfer_data_user),
	HANDLER(SM_XFER_DATA32, sm_xfer_data32_user),
	HANDLER(SM_CONFIG_XFER32, sm_config_xfer32_user),
	HANDLER(SM_XFER_DATA32V, sm_xfer_data32v_user),
	HANDLER(SM_SET_STREAM, sm_set_stream_user),
	HANDLER(SM_TX_SYNC, sm_tx_sync_user),
	HANDLER(SM_GET_STREAM_INFO, sm_get_stream_info_user),
	HANDLER(SM_GET_FIFO_MAP_INFO, sm_get_fifo_map_info_user),

	HANDLER(CAN_ADD_PROGRAM, can_add_program),
	HANDLER(ADD_PROGRAM, add_program),
	HANDLER(REMOVE_PROGRAM, remove_program),
	HANDLER(CLEAR_INSTR_MEM, clear_instr_mem),

	HANDLER(SM_CLAIM, sm_claim),
	HANDLER(SM_UNCLAIM, sm_unclaim),
	HANDLER(SM_IS_CLAIMED, sm_is_claimed),

	HANDLER(SM_INIT, sm_init),
	HANDLER(SM_SET_CONFIG, sm_set_config),
	HANDLER(SM_EXEC, sm_exec),
	HANDLER(SM_CLEAR_FIFOS, sm_clear_fifos),
	HANDLER(SM_SET_CLKDIV, sm_set_clkdiv),
	HANDLER(SM_SET_PINS, sm_set_pins),
	HANDLER(SM_SET_PINDIRS, sm_set_pindirs),
	HANDLER(SM_SET_ENABLED, sm_set_enabled),
	HANDLER(SM_RESTART, sm_restart),
	HANDLER(SM_CLKDIV_RESTART, sm_clkdiv_restart),
	HANDLER(SM_ENABLE_SYNC, sm_enable_sync),
	HANDLER(SM_PUT, sm_put),
	HANDLER(SM_GET, sm_get),
	HANDLER(SM_SET_DMACTRL, sm_set_dmactrl),
	HANDLER(SM_FIFO_STATE, sm_fifo_state),
	HANDLER(SM_DRAIN_TX, sm_drain_tx),

	HANDLER(GPIO_INIT, gpio_init),
	HANDLER(GPIO_SET_FUNCTION, gpio_set_function),
	HANDLER(GPIO_SET_PULLS, gpio_set_pulls),
	HANDLER(GPIO_SET_OUTOVER, gpio_set_outover),
	HANDLER(GPIO_SET_INOVER, gpio_set_inover),
	HANDLER(GPIO_SET_OEOVER, gpio_set_oeover),
	HANDLER(GPIO_SET_INPUT_ENABLED, gpio_set_input_enabled),
	HANDLER(GPIO_SET_DRIVE_STRENGTH, gpio_set_drive_strength),
	HANDLER(SM_STREAM_COMMIT, sm_stream_commit_user),

	HANDLER(READ_HW, read_hw),
	HANDLER(WRITE_HW, write_hw),
};

struct rp1_pio_client *rp1_pio_open(void)
{
	struct rp1_pio_client *client;

	if (!g_pio)
		return ERR_PTR(-EPROBE_DEFER);
	if (IS_ERR(g_pio))
		return ERR_CAST(g_pio);

	client = kzalloc(sizeof(*client), GFP_KERNEL);
	if (!client)
		return ERR_PTR(-ENOMEM);

	client->pio = g_pio;
	mutex_init(&client->vec_lock);
	mutex_init(&client->mmio_lock);
	mutex_init(&client->stream_lock);
	client->mmio_word_capacity = RP1_PIO_TX_MMIO_MAX_WORDS_CAP;
	client->mmio_words = kvmalloc_array(client->mmio_word_capacity,
					 sizeof(*client->mmio_words),
					 GFP_KERNEL);
	client->stream_pending_word_capacity = RP1_PIO_TX_MMIO_MAX_WORDS_CAP;
	client->stream_pending_words =
		kvmalloc_array(client->stream_pending_word_capacity,
			       sizeof(*client->stream_pending_words),
			       GFP_KERNEL);
	client->stream_pending_sm = (uint16_t)~0;
	client->stream_tx_sm = (uint16_t)~0;
	if (!client->mmio_words || !client->stream_pending_words) {
		kvfree(client->stream_pending_words);
		kvfree(client->mmio_words);
		kfree(client);
		return ERR_PTR(-ENOMEM);
	}

	return client;
}
EXPORT_SYMBOL_GPL(rp1_pio_open);

void rp1_pio_close(struct rp1_pio_client *client)
{
	struct rp1_pio_device *pio = client->pio;
	uint claimed_dmas = client->claimed_dmas;
	int i;

	mutex_lock(&client->stream_lock);
	if (client->stream_pending_bytes) {
		uint16_t pending_sm = client->stream_pending_sm;

		(void)rp1_pio_tx_flush_pending_locked(client);
		if (pending_sm < RP1_PIO_SMS_COUNT)
			(void)rp1_pio_sm_tx_sync_locked(client, pending_sm,
							RP1_PIO_TX_SYNC_WAIT_DMA |
							RP1_PIO_TX_SYNC_DRAIN_FIFO);
	}
	if (client->stream_tx_bound) {
		(void)rp1_pio_sm_tx_sync_locked(client, client->stream_tx_sm,
						RP1_PIO_TX_SYNC_WAIT_DMA |
						RP1_PIO_TX_SYNC_DRAIN_FIFO);
		client->stream_tx_bound = false;
	}
	mutex_unlock(&client->stream_lock);

	for (i = 0; claimed_dmas; i++) {
		uint mask = (1 << i);

		if (!(claimed_dmas & mask))
			continue;

		claimed_dmas &= ~mask;
		if ((i & 1) == RP1_PIO_DIR_TO_SM)
			(void)rp1_pio_sm_tx_wait_dma_idle(pio,
							  &pio->dma_configs[i >> 1][i & 1]);
	}

	claimed_dmas = client->claimed_dmas;

	/* Free any allocated resources */

	mutex_lock(&pio->lock);
	for (i = 0; claimed_dmas; i++) {
		uint mask = (1 << i);

		if (claimed_dmas & mask) {
			struct dma_info *dma = &pio->dma_configs[i >> 1][i & 1];

			claimed_dmas &= ~mask;
			rp1_pio_sm_dma_free(&pio->pdev->dev, dma);
		}
	}
	pio->claimed_dmas &= ~client->claimed_dmas;
	mutex_unlock(&pio->lock);

	if (client->claimed_sms) {
		struct rp1_pio_sm_set_enabled_args se_args = {
			.mask = client->claimed_sms, .enable = 0
		};
		struct rp1_pio_sm_claim_args uc_args = {
			.mask = client->claimed_sms
		};

		rp1_pio_sm_set_enabled(client, &se_args);
		rp1_pio_sm_unclaim(client, &uc_args);
	}

	if (client->claimed_instrs)
		rp1_pio_remove_instrs(pio, client->claimed_instrs);

	/* Reinitialise the SM? */

	kvfree(client->stream_pending_words);
	kvfree(client->mmio_words);
	kvfree(client->xfer_vecs);
	kfree(client);
}
EXPORT_SYMBOL_GPL(rp1_pio_close);

void rp1_pio_set_error(struct rp1_pio_client *client, int err)
{
	client->error = err;
}
EXPORT_SYMBOL_GPL(rp1_pio_set_error);

int rp1_pio_get_error(const struct rp1_pio_client *client)
{
	return client->error;
}
EXPORT_SYMBOL_GPL(rp1_pio_get_error);

void rp1_pio_clear_error(struct rp1_pio_client *client)
{
	client->error = 0;
}
EXPORT_SYMBOL_GPL(rp1_pio_clear_error);

static int rp1_pio_file_open(struct inode *inode, struct file *filp)
{
	struct rp1_pio_client *client;

	client = rp1_pio_open();
	if (IS_ERR(client))
		return PTR_ERR(client);

	filp->private_data = client;

	return 0;
}

static int rp1_pio_file_release(struct inode *inode, struct file *filp)
{
	struct rp1_pio_client *client = filp->private_data;

	rp1_pio_close(client);

	return 0;
}

static ssize_t rp1_pio_file_write_iter(struct kiocb *iocb, struct iov_iter *from)
{
	struct rp1_pio_client *client = iocb->ki_filp->private_data;
	struct rp1_pio_xfer_vec32 stack_vecs[RP1_PIO_XFER_VEC_STACK_COUNT];
	struct rp1_pio_xfer_vec32 *vecs = NULL;
	const void __user *contig_userbuf;
	struct dma_buf_info *dbi;
	struct dma_info *dma;
	struct scatterlist sgl[DMA_BOUNCE_BUFFER_COUNT];
	size_t coalesce_threshold;
	size_t contig_bytes;
	size_t max_mmio_bytes;
	size_t pending_capacity;
	size_t total_bytes = iov_iter_count(from);
	size_t bytes_done = 0;
	uint16_t sm;
	unsigned int vec_count = 0;
	bool vecs_locked = false;
	int ret = 0;

	if (!total_bytes)
		return 0;
	if (total_bytes & 3)
		return -EINVAL;

	mutex_lock(&client->stream_lock);

	if (!client->stream_tx_bound) {
		ret = -EINVAL;
		goto out_unlock;
	}

	sm = client->stream_tx_sm;
	dma = &client->pio->dma_configs[sm][RP1_PIO_DIR_TO_SM];
	if (!dma->chan || !dma->buf_count) {
		ret = -EINVAL;
		goto out_unlock;
	}

	ret = rp1_pio_sm_tx_stream_cyclic_write_iter(client, sm, dma, from);
	if (ret != -EAGAIN) {
		if (ret > 0)
			bytes_done = ret;
		goto out_unlock;
	}

	coalesce_threshold = rp1_pio_stream_coalesce_threshold(client, dma, from);
	pending_capacity = rp1_pio_stream_pending_capacity(client, dma);

	if (client->stream_pending_bytes &&
	    (!coalesce_threshold ||
	     client->stream_pending_bytes >= coalesce_threshold ||
	     client->stream_pending_bytes + total_bytes > pending_capacity)) {
		ret = rp1_pio_stream_flush_pending_locked(client, sm, dma);
		if (ret)
			goto out_unlock;
	}

	if (coalesce_threshold && total_bytes < coalesce_threshold &&
	    total_bytes <= pending_capacity &&
	    client->stream_pending_bytes + total_bytes <= pending_capacity) {
		size_t copied;
		char *dst = (char *)client->stream_pending_words + client->stream_pending_bytes;

		copied = copy_from_iter(dst, total_bytes, from);
		if (copied != total_bytes) {
			if (copied)
				iov_iter_revert(from, copied);
			ret = -EFAULT;
			goto out_unlock;
		}

		client->stream_pending_sm = sm;
		client->stream_pending_bytes += total_bytes;
		bytes_done = total_bytes;
		goto out_unlock;
	}

	contig_bytes = total_bytes;
	if (rp1_pio_stream_iter_contiguous_userbuf(from, &contig_userbuf, &contig_bytes)) {
		ret = rp1_pio_sm_tx_user_mmio_mapped(client, sm, dma,
						     contig_userbuf, contig_bytes,
						     rp1_pio_tx_mmio_max_words);
		if (!ret) {
			iov_iter_advance(from, contig_bytes);
			bytes_done = contig_bytes;
			goto out_unlock;
		}
		if (ret != -EAGAIN)
			goto out_unlock;

		ret = rp1_pio_sm_tx_user_mmio(client, sm, contig_userbuf,
					      contig_bytes);
		if (!ret) {
			iov_iter_advance(from, contig_bytes);
			bytes_done = contig_bytes;
			goto out_unlock;
		}
		if (ret != -EAGAIN)
			goto out_unlock;
	}

	if (rp1_pio_tx_stream_use_vec && user_backed_iter(from)) {
		ret = rp1_pio_stream_iter_vec_count(from, &vec_count);
		if (!ret) {
			if (vec_count <= RP1_PIO_XFER_VEC_STACK_COUNT) {
				vecs = stack_vecs;
			} else {
				vecs = rp1_pio_client_xfer_vecs_lock(client, vec_count);
				if (IS_ERR(vecs)) {
					ret = PTR_ERR(vecs);
					vecs = NULL;
					goto out_unlock;
				}
				vecs_locked = true;
			}

			ret = rp1_pio_stream_iter_build_vecs(from, vecs, vec_count,
							     &vec_count);
			if (!ret) {
				if (vec_count > 1) {
					ret = rp1_pio_sm_tx_user_vec(client, sm, dma, vecs,
								     vec_count, total_bytes);
					if (!ret) {
						iov_iter_advance(from, total_bytes);
						bytes_done = total_bytes;
					}
					goto out_unlock;
				}
			} else if (ret != -EAGAIN) {
				goto out_unlock;
			}

			if (vecs_locked) {
				rp1_pio_client_xfer_vecs_unlock(client);
				vecs_locked = false;
			}
			vecs = NULL;
			vec_count = 0;
		} else if (ret != -EAGAIN) {
			goto out_unlock;
		}
		ret = 0;
	}

	max_mmio_bytes = min_t(unsigned int, rp1_pio_tx_mmio_max_words,
			       RP1_PIO_TX_MMIO_MAX_WORDS_CAP) * sizeof(u32);
	if (total_bytes && (total_bytes <= max_mmio_bytes ||
			    (rp1_pio_tx_mmio_blind && rp1_pio_tx_mmio_large))) {
		u32 *words;
		size_t bytes_left = total_bytes;
		unsigned int max_words = min_t(unsigned int, rp1_pio_tx_mmio_max_words,
					       RP1_PIO_TX_MMIO_MAX_WORDS_CAP);

		words = rp1_pio_client_mmio_words_lock(client, max_words);
		if (words) {
			while (bytes_left) {
				size_t chunk = min(bytes_left, max_mmio_bytes);
				size_t copied;

				copied = copy_from_iter(words, chunk, from);
				if (copied != chunk) {
					if (copied)
						iov_iter_revert(from, copied);
					ret = -EFAULT;
					break;
				}

				ret = rp1_pio_sm_tx_mmio_words(client, sm, words,
							       chunk / sizeof(*words),
							       max_words);
				if (ret) {
					iov_iter_revert(from, chunk);
					break;
				}

				bytes_left -= chunk;
				bytes_done += chunk;
			}

			rp1_pio_client_mmio_words_unlock(client);
			if (bytes_done || ret)
				goto out_unlock;
		}
	}

	if (user_backed_iter(from) &&
	    total_bytes >= rp1_pio_tx_user_pages_min_bytes) {
		ret = rp1_pio_stream_iter_vec_count(from, &vec_count);
		if (!ret) {
			if (vec_count <= RP1_PIO_XFER_VEC_STACK_COUNT) {
				vecs = stack_vecs;
			} else {
				vecs = rp1_pio_client_xfer_vecs_lock(client, vec_count);
				if (IS_ERR(vecs)) {
					ret = PTR_ERR(vecs);
					vecs = NULL;
					goto out_unlock;
				}
				vecs_locked = true;
			}

			ret = rp1_pio_stream_iter_build_vecs(from, vecs, vec_count,
							     &vec_count);
		}

		if (!ret) {
			if (vec_count == 1)
				ret = rp1_pio_sm_tx_user_direct(client->pio, dma,
								u64_to_user_ptr(vecs[0].data),
								vecs[0].data_bytes);
			else
				ret = rp1_pio_sm_tx_user_vec_direct(client->pio, dma,
								    vecs, vec_count,
								total_bytes);
			if (!ret) {
				iov_iter_advance(from, total_bytes);
				bytes_done = total_bytes;
				goto out_unlock;
			}
			if (ret != -EAGAIN)
				goto out_unlock;
		} else if (ret != -EAGAIN) {
			goto out_unlock;
		}

		if (vecs_locked) {
			rp1_pio_client_xfer_vecs_unlock(client);
			vecs_locked = false;
		}
		vecs = NULL;
		vec_count = 0;
	}

	if (total_bytes && total_bytes <= max_mmio_bytes) {
		u32 *words;
		const char *src;
		size_t bytes_left = total_bytes;
		size_t copied;

		words = rp1_pio_client_mmio_words_lock(client,
						       total_bytes / sizeof(*words));
		if (!words)
			goto skip_small_mmio;
		src = (const char *)words;

		copied = copy_from_iter(words, total_bytes, from);
		if (copied != total_bytes) {
			if (copied)
				iov_iter_revert(from, copied);
			ret = -EFAULT;
			rp1_pio_client_mmio_words_unlock(client);
			goto out_unlock;
		}

		ret = rp1_pio_sm_tx_mmio_try(client, sm, words,
					     total_bytes / sizeof(*words),
					     rp1_pio_tx_mmio_max_words);
		if (!ret) {
			bytes_done = total_bytes;
			rp1_pio_client_mmio_words_unlock(client);
			goto out_unlock;
		}

		while (bytes_left) {
			size_t chunk = rp1_pio_dma_tx_chunk_bytes(dma, bytes_left);

			ret = rp1_pio_dma_tx_wait_slot(client->pio, dma);
			if (ret) {
				iov_iter_revert(from, bytes_left);
				rp1_pio_client_mmio_words_unlock(client);
				goto out_unlock;
			}

			dbi = rp1_pio_dma_tx_current_buf(dma);
			memcpy(dbi->buf, src, chunk);

			ret = rp1_pio_sm_tx_submit_prepared_buf(client->pio, dma,
								chunk);
			if (ret) {
				iov_iter_revert(from, bytes_left);
				rp1_pio_client_mmio_words_unlock(client);
				goto out_unlock;
			}

			src += chunk;
			bytes_left -= chunk;
			bytes_done += chunk;
		}

		rp1_pio_client_mmio_words_unlock(client);
		goto out_unlock;
	}

skip_small_mmio:
	while (iov_iter_count(from)) {
		unsigned int free_slots;
		unsigned int batch = 0;
		size_t batch_bytes = 0;

		free_slots = dma->buf_count - min_t(unsigned int,
						    dma->head_idx - dma->tail_idx,
						    dma->buf_count);
		if (!free_slots) {
			ret = rp1_pio_dma_tx_wait_slot(client->pio, dma);
			if (ret)
				goto out_unlock;
			continue;
		}

		sg_init_table(sgl, dma->buf_count);
		while (batch < free_slots && iov_iter_count(from)) {
			size_t chunk = rp1_pio_dma_tx_chunk_bytes(dma,
								  iov_iter_count(from));
			size_t copied;

			dbi = rp1_pio_dma_tx_buf(dma,
						 (dma->head_idx + batch) % dma->buf_count);
			copied = copy_from_iter(dbi->buf, chunk, from);
			if (copied != chunk) {
				if (copied)
					iov_iter_revert(from, copied);
				ret = -EFAULT;
				goto out_unlock;
			}

			sg_dma_address(&sgl[batch]) = dbi->dma_addr;
			sg_dma_len(&sgl[batch]) = chunk;
			batch_bytes += chunk;
			batch++;
		}

		ret = rp1_pio_sm_tx_submit_prepared_sg(client->pio, dma, sgl, batch);
		if (ret) {
			iov_iter_revert(from, batch_bytes);
			goto out_unlock;
		}

		bytes_done += batch_bytes;
	}

out_unlock:
	if (vecs_locked)
		rp1_pio_client_xfer_vecs_unlock(client);
	mutex_unlock(&client->stream_lock);
	return bytes_done ? (ssize_t)bytes_done : ret;
}

static int rp1_pio_file_fsync(struct file *filp, loff_t start, loff_t end,
			      int datasync)
{
	struct rp1_pio_client *client = filp->private_data;
	int ret = 0;

	(void)start;
	(void)end;
	(void)datasync;

	mutex_lock(&client->stream_lock);
	if (client->stream_tx_bound)
		ret = rp1_pio_sm_tx_sync_locked(client, client->stream_tx_sm,
						RP1_PIO_TX_SYNC_WAIT_DMA |
						RP1_PIO_TX_SYNC_DRAIN_FIFO);
	mutex_unlock(&client->stream_lock);

	return ret;
}

static int rp1_pio_file_mmap(struct file *filp, struct vm_area_struct *vma)
{
	struct rp1_pio_client *client = filp->private_data;
	struct dma_info *dma;
	size_t map_bytes = vma->vm_end - vma->vm_start;
	size_t total_bytes;
	phys_addr_t phys_base;
	bool fifo_wc = false;
	int ret;

	if (vma->vm_pgoff == RP1_PIO_FILE_MMAP_FIFO_PGOFF ||
	    vma->vm_pgoff == RP1_PIO_FILE_MMAP_FIFO_WC_PGOFF) {
		if (!client->claimed_sms)
			return -EPERM;
		if (!client->pio->membase)
			return -EOPNOTSUPP;
		if (map_bytes != PAGE_SIZE)
			return -EINVAL;

		fifo_wc = (vma->vm_pgoff == RP1_PIO_FILE_MMAP_FIFO_WC_PGOFF);
		phys_base = client->pio->phys_addr & PAGE_MASK;
		vm_flags_set(vma, VM_IO | VM_PFNMAP | VM_DONTCOPY |
			     VM_DONTEXPAND | VM_DONTDUMP);
		if (fifo_wc)
			vma->vm_page_prot = pgprot_writecombine(vma->vm_page_prot);
		else
			vma->vm_page_prot = phys_mem_access_prot(filp,
								 PFN_DOWN(phys_base),
								 PAGE_SIZE,
								 vma->vm_page_prot);
		return remap_pfn_range(vma, vma->vm_start, PFN_DOWN(phys_base),
				       PAGE_SIZE, vma->vm_page_prot);
	}

	if (vma->vm_pgoff)
		return -EINVAL;

	mutex_lock(&client->stream_lock);

	if (!client->stream_tx_bound) {
		ret = -EINVAL;
		goto out_unlock;
	}

	dma = &client->pio->dma_configs[client->stream_tx_sm][RP1_PIO_DIR_TO_SM];
	if (!dma->buf_base || !dma->alloc_dev) {
		ret = -EOPNOTSUPP;
		goto out_unlock;
	}

	total_bytes = dma->alloc_buf_size * dma->buf_count;
	if (map_bytes != total_bytes) {
		ret = -EINVAL;
		goto out_unlock;
	}

	ret = dma_mmap_coherent(dma->alloc_dev, vma, dma->buf_base,
				dma->buf_base_dma_addr, total_bytes);

out_unlock:
	mutex_unlock(&client->stream_lock);
	return ret;
}

static long rp1_pio_ioctl(struct file *filp, unsigned int ioctl_num,
			  unsigned long ioctl_param)
{
	struct rp1_pio_client *client = filp->private_data;
	struct device *dev = &client->pio->pdev->dev;
	void __user *argp = (void __user *)ioctl_param;
	int nr = _IOC_NR(ioctl_num);
	int sz = _IOC_SIZE(ioctl_num);
	struct handler_info *hdlr = &ioctl_handlers[nr];
	uint32_t argbuf[MAX_ARG_SIZE/sizeof(uint32_t)];
	int ret;

	switch (ioctl_num) {
	case PIO_IOC_SM_GET_STREAM_INFO:
	{
		struct rp1_pio_sm_stream_info_args args;

		if (copy_from_user(&args, argp, sizeof(args)))
			return -EFAULT;
		ret = rp1_pio_sm_get_stream_info_user(client, &args);
		if (ret > 0 && copy_to_user(argp, &args, ret))
			ret = -EFAULT;
		return ret;
	}
	case PIO_IOC_SM_STREAM_COMMIT:
	{
		struct rp1_pio_sm_stream_commit_args args;

		if (copy_from_user(&args, argp, sizeof(args)))
			return -EFAULT;
		return rp1_pio_sm_stream_commit_user(client, &args);
	}
	default:
		break;
	}

	if (nr >= ARRAY_SIZE(ioctl_handlers) || !hdlr->func) {
		dev_err(dev, "unknown ioctl: %x\n", ioctl_num);
		return -EOPNOTSUPP;
	}

	if (sz != hdlr->argsize) {
		dev_err(dev, "wrong %s argsize (expected %d, got %d)\n",
			hdlr->name, hdlr->argsize, sz);
		return -EINVAL;
	}

	if (copy_from_user(argbuf, argp, sz))
		return -EFAULT;

	ret = (hdlr->func)(client, argbuf);
	dev_dbg(dev, "%s: %s -> %d\n", __func__, hdlr->name, ret);
	if (ret > 0) {
		if (copy_to_user(argp, argbuf, ret))
			ret = -EFAULT;
	}

	return ret;
}

#ifdef CONFIG_COMPAT

struct rp1_pio_sm_xfer_data_args_compat {
	uint16_t sm;
	uint16_t dir;
	uint16_t data_bytes;
	compat_uptr_t data;
};

struct rp1_pio_sm_xfer_data32_args_compat {
	uint16_t sm;
	uint16_t dir;
	uint32_t data_bytes;
	compat_uptr_t data;
};

struct rp1_access_hw_args_compat {
	uint32_t addr;
	uint32_t len;
	compat_uptr_t data;
};

#define PIO_IOC_SM_XFER_DATA_COMPAT \
	_IOW(PIO_IOC_MAGIC, 1, struct rp1_pio_sm_xfer_data_args_compat)
#define PIO_IOC_SM_XFER_DATA32_COMPAT \
	_IOW(PIO_IOC_MAGIC, 2, struct rp1_pio_sm_xfer_data32_args_compat)
#define PIO_IOC_READ_HW_COMPAT _IOW(PIO_IOC_MAGIC, 8, struct rp1_access_hw_args_compat)
#define PIO_IOC_WRITE_HW_COMPAT _IOW(PIO_IOC_MAGIC, 9, struct rp1_access_hw_args_compat)

static long rp1_pio_compat_ioctl(struct file *filp, unsigned int ioctl_num,
				 unsigned long ioctl_param)
{
	struct rp1_pio_client *client = filp->private_data;

	switch (ioctl_num) {
	case PIO_IOC_SM_XFER_DATA_COMPAT:
	{
		struct rp1_pio_sm_xfer_data_args_compat compat_param;
		struct rp1_pio_sm_xfer_data_args param;

		if (copy_from_user(&compat_param, compat_ptr(ioctl_param), sizeof(compat_param)))
			return -EFAULT;
		param.sm = compat_param.sm;
		param.dir = compat_param.dir;
		param.data_bytes = compat_param.data_bytes;
		param.data = compat_ptr(compat_param.data);
		return rp1_pio_sm_xfer_data_user(client, &param);
	}
	case PIO_IOC_SM_XFER_DATA32_COMPAT:
	{
		struct rp1_pio_sm_xfer_data32_args_compat compat_param;
		struct rp1_pio_sm_xfer_data32_args param;

		if (copy_from_user(&compat_param, compat_ptr(ioctl_param), sizeof(compat_param)))
			return -EFAULT;
		param.sm = compat_param.sm;
		param.dir = compat_param.dir;
		param.data_bytes = compat_param.data_bytes;
		param.data = compat_ptr(compat_param.data);
		return rp1_pio_sm_xfer_data32_user(client, &param);
	}

	case PIO_IOC_READ_HW_COMPAT:
	case PIO_IOC_WRITE_HW_COMPAT:
	{
		struct rp1_access_hw_args_compat compat_param;
		struct rp1_access_hw_args param;

		if (copy_from_user(&compat_param, compat_ptr(ioctl_param), sizeof(compat_param)))
			return -EFAULT;
		param.addr = compat_param.addr;
		param.len = compat_param.len;
		param.data = compat_ptr(compat_param.data);
		if (ioctl_num == PIO_IOC_READ_HW_COMPAT)
			return rp1_pio_read_hw(client, &param);
		else
			return rp1_pio_write_hw(client, &param);
	}
	default:
		return rp1_pio_ioctl(filp, ioctl_num, ioctl_param);
	}
}
#else
#define rp1_pio_compat_ioctl NULL
#endif

const struct file_operations rp1_pio_fops = {
	.owner =	THIS_MODULE,
	.open =		rp1_pio_file_open,
	.release =	rp1_pio_file_release,
	.write_iter =	rp1_pio_file_write_iter,
	.fsync =	rp1_pio_file_fsync,
	.mmap =		rp1_pio_file_mmap,
	.unlocked_ioctl = rp1_pio_ioctl,
	.compat_ioctl = rp1_pio_compat_ioctl,
};

static int rp1_pio_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct resource *ioresource;
	struct rp1_pio_device *pio;
	struct rp1_firmware *fw;
	uint32_t op_count = 0;
	uint32_t op_base = 0;
	struct device *cdev;
	char dev_name[16];
	void *p;
	int ret;
	int i;

	/* Run-time check for a build-time misconfiguration */
	for (i = 0; i < ARRAY_SIZE(ioctl_handlers); i++) {
		struct handler_info *hdlr = &ioctl_handlers[i];

		if (WARN_ON(hdlr->argsize > MAX_ARG_SIZE))
			return -EINVAL;
	}

	pdev->id = of_alias_get_id(pdev->dev.of_node, "pio");
	if (pdev->id < 0)
		return dev_err_probe(dev, pdev->id, "alias is missing\n");

	fw = devm_rp1_firmware_get(dev, dev->of_node);
	if (!fw)
		return dev_err_probe(dev, -EPROBE_DEFER, "failed to find RP1 firmware driver\n");
	if (IS_ERR(fw)) {
		dev_warn(dev, "failed to contact RP1 firmware\n");
		ret = PTR_ERR(fw);
		goto out_err;
	}
	ret = rp1_firmware_get_feature(fw, FOURCC_PIO, &op_base, &op_count);
	if (ret < 0)
		goto out_err;

	pio = devm_kzalloc(&pdev->dev, sizeof(*pio), GFP_KERNEL);
	if (!pio) {
		ret = -ENOMEM;
		goto out_err;
	}

	platform_set_drvdata(pdev, pio);
	pio->fw_pio_base = op_base;
	pio->fw_pio_count = op_count;
	pio->pdev = pdev;
	pio->fw = fw;
	pio->sram_pool = of_gen_pool_get(dev->of_node, "sram", 0);
	if (pio->sram_pool)
		dev_info(dev, "using %zu bytes of RP1 SRAM for TX DMA bounce buffers\n",
			 gen_pool_size(pio->sram_pool));
	if (pio->sram_pool && rp1_pio_tx_use_sram)
		dev_warn(dev, "experimental RP1 SRAM sharing enabled; ensure firmware reserves this pool\n");
	else if (rp1_pio_tx_use_sram)
		dev_info(dev, "RP1 SRAM unavailable; TX DMA will use coherent memory\n");
	mutex_init(&pio->lock);
	mutex_init(&pio->instr_mutex);

	p = devm_platform_get_and_ioremap_resource(pdev, 0, &ioresource);
	if (IS_ERR(p)) {
		ret = PTR_ERR(p);
		goto out_err;
	}

	pio->membase = p;
	pio->phys_addr = ioresource->start;

	ret = alloc_chrdev_region(&pio->dev_num, 0, 1, DRIVER_NAME);
	if (ret < 0) {
		dev_err(dev, "alloc_chrdev_region failed (rc=%d)\n", ret);
		goto out_err;
	}

	pio->dev_class = class_create(DRIVER_NAME);
	if (IS_ERR(pio->dev_class)) {
		ret = PTR_ERR(pio->dev_class);
		dev_err(dev, "class_create failed (err %d)\n", ret);
		goto out_unregister;
	}

	cdev_init(&pio->cdev, &rp1_pio_fops);
	ret = cdev_add(&pio->cdev, pio->dev_num, 1);
	if (ret) {
		dev_err(dev, "cdev_add failed (err %d)\n", ret);
		goto out_class_destroy;
	}

	sprintf(dev_name, "pio%d", pdev->id);
	cdev = device_create(pio->dev_class, NULL, pio->dev_num, NULL, dev_name);
	if (IS_ERR(cdev)) {
		ret = PTR_ERR(cdev);
		dev_err(dev, "%s: device_create failed (err %d)\n", __func__, ret);
		goto out_cdev_del;
	}

	g_pio = pio;

	dev_info(dev, "Created instance as %s\n", dev_name);
	return 0;

out_cdev_del:
	cdev_del(&pio->cdev);

out_class_destroy:
	class_destroy(pio->dev_class);

out_unregister:
	unregister_chrdev_region(pio->dev_num, 1);

out_err:
	g_pio = ERR_PTR(ret);
	return ret;
}

static void rp1_pio_remove(struct platform_device *pdev)
{
	struct rp1_pio_device *pio = platform_get_drvdata(pdev);

	/* There should be no clients */

	if (g_pio == pio)
		g_pio = NULL;

	device_destroy(pio->dev_class, pio->dev_num);
	cdev_del(&pio->cdev);
	class_destroy(pio->dev_class);
	unregister_chrdev_region(pio->dev_num, 1);
}

static const struct of_device_id rp1_pio_ids[] = {
	{ .compatible = "raspberrypi,rp1-pio" },
	{ }
};
MODULE_DEVICE_TABLE(of, rp1_pio_ids);

static struct platform_driver rp1_pio_driver = {
	.driver	= {
		.name		= "rp1-pio",
		.of_match_table	= of_match_ptr(rp1_pio_ids),
	},
	.probe		= rp1_pio_probe,
	.remove_new	= rp1_pio_remove,
	.shutdown	= rp1_pio_remove,
};

module_platform_driver(rp1_pio_driver);

MODULE_DESCRIPTION("PIO controller driver for Raspberry Pi RP1");
MODULE_AUTHOR("Phil Elwell");
MODULE_LICENSE("GPL");
