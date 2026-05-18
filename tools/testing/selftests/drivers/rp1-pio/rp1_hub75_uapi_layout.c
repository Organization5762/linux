/*
 * Offline ABI layout probe for the RP1 HUB75 userspace header.
 */

#include <stddef.h>
#include <stdio.h>

#include <misc/rp1_hub75_if.h>

static int check_eq(const char *name, size_t actual, size_t expected)
{
	if (actual == expected)
		return 0;

	fprintf(stderr, "%s=%zu expected=%zu\n", name, actual, expected);
	return 1;
}

int main(void)
{
	int failed = 0;

	failed |= check_eq("sizeof(struct rp1h_config)",
			   sizeof(struct rp1h_config), 88);
	failed |= check_eq("offsetof(struct rp1h_config, stream_format)",
			   offsetof(struct rp1h_config, stream_format), 32);
	failed |= check_eq("offsetof(struct rp1h_config, words_per_row_plane_aligned)",
			   offsetof(struct rp1h_config, words_per_row_plane_aligned), 52);
	failed |= check_eq("offsetof(struct rp1h_config, lane_count)",
			   offsetof(struct rp1h_config, lane_count), 60);
	failed |= check_eq("offsetof(struct rp1h_config, slot_count)",
			   offsetof(struct rp1h_config, slot_count), 72);
	failed |= check_eq("offsetof(struct rp1h_config, reserved1)",
			   offsetof(struct rp1h_config, reserved1), 80);
	failed |= check_eq("sizeof(struct rp1h_pack_frame)",
			   sizeof(struct rp1h_pack_frame), 16);
	failed |= check_eq("offsetof(struct rp1h_pack_frame, data)",
			   offsetof(struct rp1h_pack_frame, data), 8);
	failed |= check_eq("sizeof(struct rp1h_queue_frame)",
			   sizeof(struct rp1h_queue_frame), 32);
	failed |= check_eq("offsetof(struct rp1h_queue_frame, flags)",
			   offsetof(struct rp1h_queue_frame, flags), 8);
	failed |= check_eq("offsetof(struct rp1h_queue_frame, slot_index)",
			   offsetof(struct rp1h_queue_frame, slot_index), 12);
	failed |= check_eq("offsetof(struct rp1h_queue_frame, data)",
			   offsetof(struct rp1h_queue_frame, data), 16);
	failed |= check_eq("offsetof(struct rp1h_queue_frame, seq)",
			   offsetof(struct rp1h_queue_frame, seq), 24);
	failed |= check_eq("sizeof(struct rp1h_wait_present)",
			   sizeof(struct rp1h_wait_present), 24);
	failed |= check_eq("offsetof(struct rp1h_wait_present, timeout_ns)",
			   offsetof(struct rp1h_wait_present, timeout_ns), 8);
	failed |= check_eq("offsetof(struct rp1h_wait_present, presented_seq)",
			   offsetof(struct rp1h_wait_present, presented_seq), 16);
	failed |= check_eq("sizeof(struct rp1h_vsync)",
			   sizeof(struct rp1h_vsync), 24);
	failed |= check_eq("offsetof(struct rp1h_vsync, flags)",
			   offsetof(struct rp1h_vsync, flags), 4);
	failed |= check_eq("offsetof(struct rp1h_vsync, presented_seq)",
			   offsetof(struct rp1h_vsync, presented_seq), 8);
	failed |= check_eq("offsetof(struct rp1h_vsync, displayed_slot)",
			   offsetof(struct rp1h_vsync, displayed_slot), 12);
	failed |= check_eq("sizeof(struct rp1h_stats)",
			   sizeof(struct rp1h_stats), 24);
	failed |= check_eq("offsetof(struct rp1h_stats, words_per_frame)",
			   offsetof(struct rp1h_stats, words_per_frame), 20);
	failed |= check_eq("sizeof(struct rp1h_present_stats)",
			   sizeof(struct rp1h_present_stats), 36);
	failed |= check_eq("offsetof(struct rp1h_present_stats, presented_seq)",
			   offsetof(struct rp1h_present_stats, presented_seq), 24);
	failed |= check_eq("offsetof(struct rp1h_present_stats, displayed_slot)",
			   offsetof(struct rp1h_present_stats, displayed_slot), 28);
	failed |= check_eq("offsetof(struct rp1h_present_stats, pending_slot)",
			   offsetof(struct rp1h_present_stats, pending_slot), 32);
	failed |= check_eq("sizeof(struct rp1h_worker_control)",
			   sizeof(struct rp1h_worker_control), 32);
	failed |= check_eq("sizeof(struct rp1h_worker_status)",
			   sizeof(struct rp1h_worker_status), 80);
	failed |= check_eq("offsetof(struct rp1h_worker_status, last_vsync_ns)",
			   offsetof(struct rp1h_worker_status, last_vsync_ns), 56);
	failed |= check_eq("sizeof(struct rp1h_mmap_header)",
			   sizeof(struct rp1h_mmap_header), 220);
	failed |= check_eq("offsetof(struct rp1h_mmap_header, dwell)",
			   offsetof(struct rp1h_mmap_header, dwell), 88);
	failed |= check_eq("offsetof(struct rp1h_mmap_header, stream_format)",
			   offsetof(struct rp1h_mmap_header, stream_format), 132);
	failed |= check_eq("offsetof(struct rp1h_mmap_header, words_per_row_plane_aligned)",
			   offsetof(struct rp1h_mmap_header, words_per_row_plane_aligned), 160);
	failed |= check_eq("offsetof(struct rp1h_mmap_header, lane_count)",
			   offsetof(struct rp1h_mmap_header, lane_count), 168);
	failed |= check_eq("offsetof(struct rp1h_mmap_header, slot_count)",
			   offsetof(struct rp1h_mmap_header, slot_count), 180);
	failed |= check_eq("offsetof(struct rp1h_mmap_header, slot_stride_bytes)",
			   offsetof(struct rp1h_mmap_header, slot_stride_bytes), 184);
	failed |= check_eq("offsetof(struct rp1h_mmap_header, producer_head)",
			   offsetof(struct rp1h_mmap_header, producer_head), 188);
	failed |= check_eq("offsetof(struct rp1h_mmap_header, consumer_tail)",
			   offsetof(struct rp1h_mmap_header, consumer_tail), 192);
	failed |= check_eq("offsetof(struct rp1h_mmap_header, buffer_dma_addr_lo)",
			   offsetof(struct rp1h_mmap_header, buffer_dma_addr_lo), 196);
	failed |= check_eq("offsetof(struct rp1h_mmap_header, slot_dma_addr_lo)",
			   offsetof(struct rp1h_mmap_header, slot_dma_addr_lo), 204);
	failed |= check_eq("RP1H_CONFIG", RP1H_CONFIG, 3227011136U);
	failed |= check_eq("RP1H_PACK_FRAME", RP1H_PACK_FRAME, 2148550721U);
	failed |= check_eq("RP1H_GET_STATS", RP1H_GET_STATS, 1075333186U);
	failed |= check_eq("RP1H_QUEUE_FRAME", RP1H_QUEUE_FRAME, 3223341123U);
	failed |= check_eq("RP1H_WAIT_PRESENT", RP1H_WAIT_PRESENT, 3222816836U);
	failed |= check_eq("RP1H_SIGNAL_VSYNC", RP1H_SIGNAL_VSYNC, 3222816837U);
	failed |= check_eq("RP1H_GET_PRESENT_STATS", RP1H_GET_PRESENT_STATS,
			   1076119622U);
	failed |= check_eq("RP1H_START_WORKER", RP1H_START_WORKER, 2149599303U);
	failed |= check_eq("RP1H_STOP_WORKER", RP1H_STOP_WORKER, 2149599304U);
	failed |= check_eq("RP1H_GET_WORKER_STATUS", RP1H_GET_WORKER_STATUS,
			   1079003209U);
	failed |= check_eq("RP1H_QUEUE_F_NONBLOCK", RP1H_QUEUE_F_NONBLOCK, 1);
	failed |= check_eq("RP1H_QUEUE_F_REPLACE_PENDING",
			   RP1H_QUEUE_F_REPLACE_PENDING, 2);
	failed |= check_eq("RP1H_WORKER_F_EXTERNAL_VSYNC",
			   RP1H_WORKER_F_EXTERNAL_VSYNC, 1);
	failed |= check_eq("RP1H_WORKER_RUNNING", RP1H_WORKER_RUNNING, 2);

	if (failed)
		return 1;

	puts("rp1_hub75_uapi_layout=PASS");
	return 0;
}
