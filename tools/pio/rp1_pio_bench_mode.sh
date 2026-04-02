#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later

set -eu
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH

DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)

MODE=${1:-optimized}
shift || true

case "$MODE" in
baseline)
	ALIGN=0
	CYCLIC=0
	SRAM=0
	TX_SLOT_FLOOR_BYTES=0
	USERPAGES=0
	USERPAGES_CACHE=0
	TX_MMIO_USER_PAGES=0
	TX_SKIP_CPU_SYNC=0
	TX_REUSE_DESC=0
	TX_USE_MMIO=0
	TX_MMIO_BLIND=0
	TX_MMIO_LARGE=0
	TX_MMIO_MAX_WORDS=8
	TX_BATCH_MMIO_MAX_WORDS=8
	TX_IOCTL_COALESCE_BYTES=0
	MIN_BUFS=1
	;;
buffered)
	ALIGN=0
	CYCLIC=0
	SRAM=0
	TX_SLOT_FLOOR_BYTES=0
	USERPAGES=0
	USERPAGES_CACHE=0
	TX_MMIO_USER_PAGES=0
	TX_SKIP_CPU_SYNC=0
	TX_REUSE_DESC=0
	TX_USE_MMIO=0
	TX_MMIO_BLIND=0
	TX_MMIO_LARGE=0
	TX_MMIO_MAX_WORDS=8
	TX_BATCH_MMIO_MAX_WORDS=8
	TX_IOCTL_COALESCE_BYTES=0
	MIN_BUFS=4
	;;
align|aligned)
	ALIGN=1
	CYCLIC=0
	SRAM=0
	TX_SLOT_FLOOR_BYTES=0
	USERPAGES=0
	USERPAGES_CACHE=0
	TX_MMIO_USER_PAGES=0
	TX_SKIP_CPU_SYNC=0
	TX_REUSE_DESC=0
	TX_USE_MMIO=0
	TX_MMIO_BLIND=0
	TX_MMIO_LARGE=0
	TX_MMIO_MAX_WORDS=8
	TX_BATCH_MMIO_MAX_WORDS=8
	TX_IOCTL_COALESCE_BYTES=0
	MIN_BUFS=4
	;;
optimized|best)
	ALIGN=1
	CYCLIC=0
	SRAM=0
	TX_SLOT_FLOOR_BYTES=262144
	USERPAGES=0
	USERPAGES_CACHE=0
	TX_MMIO_USER_PAGES=0
	TX_SKIP_CPU_SYNC=0
	TX_REUSE_DESC=0
	TX_USE_MMIO=1
	TX_MMIO_BLIND=1
	TX_MMIO_LARGE=1
	TX_MMIO_MAX_WORDS=16384
	TX_BATCH_MMIO_MAX_WORDS=16384
	TX_IOCTL_COALESCE_BYTES=4096
	MIN_BUFS=4
	;;
bulk|bulkdma)
	ALIGN=1
	CYCLIC=0
	SRAM=0
	TX_SLOT_FLOOR_BYTES=262144
	USERPAGES=0
	USERPAGES_CACHE=0
	TX_MMIO_USER_PAGES=0
	TX_SKIP_CPU_SYNC=0
	TX_REUSE_DESC=0
	TX_USE_MMIO=1
	TX_MMIO_BLIND=1
	TX_MMIO_LARGE=1
	TX_MMIO_MAX_WORDS=16384
	TX_BATCH_MMIO_MAX_WORDS=16384
	TX_IOCTL_COALESCE_BYTES=4096
	MIN_BUFS=4
	;;
sram)
	ALIGN=1
	CYCLIC=0
	SRAM=1
	TX_SLOT_FLOOR_BYTES=0
	USERPAGES=0
	USERPAGES_CACHE=0
	TX_MMIO_USER_PAGES=0
	TX_SKIP_CPU_SYNC=0
	TX_REUSE_DESC=0
	TX_USE_MMIO=1
	TX_MMIO_BLIND=0
	TX_MMIO_LARGE=0
	TX_MMIO_MAX_WORDS=8
	TX_BATCH_MMIO_MAX_WORDS=8
	TX_IOCTL_COALESCE_BYTES=0
	MIN_BUFS=4
	;;
cyclic)
	ALIGN=1
	CYCLIC=1
	SRAM=0
	TX_SLOT_FLOOR_BYTES=0
	USERPAGES=0
	USERPAGES_CACHE=0
	TX_MMIO_USER_PAGES=0
	TX_SKIP_CPU_SYNC=0
	TX_REUSE_DESC=0
	TX_USE_MMIO=1
	TX_MMIO_BLIND=0
	TX_MMIO_LARGE=0
	TX_MMIO_MAX_WORDS=8
	TX_BATCH_MMIO_MAX_WORDS=8
	TX_IOCTL_COALESCE_BYTES=0
	MIN_BUFS=4
	;;
userpages)
	ALIGN=1
	CYCLIC=0
	SRAM=0
	TX_SLOT_FLOOR_BYTES=0
	USERPAGES=1
	USERPAGES_CACHE=1
	TX_MMIO_USER_PAGES=1
	TX_SKIP_CPU_SYNC=0
	TX_REUSE_DESC=0
	TX_USE_MMIO=1
	TX_MMIO_BLIND=1
	TX_MMIO_LARGE=1
	TX_MMIO_MAX_WORDS=16384
	TX_BATCH_MMIO_MAX_WORDS=16384
	TX_IOCTL_COALESCE_BYTES=4096
	MIN_BUFS=4
	;;
userpages_nocache)
	ALIGN=1
	CYCLIC=0
	SRAM=0
	TX_SLOT_FLOOR_BYTES=0
	USERPAGES=1
	USERPAGES_CACHE=0
	TX_MMIO_USER_PAGES=0
	TX_SKIP_CPU_SYNC=0
	TX_REUSE_DESC=0
	TX_USE_MMIO=1
	TX_MMIO_BLIND=1
	TX_MMIO_LARGE=1
	TX_MMIO_MAX_WORDS=16384
	TX_BATCH_MMIO_MAX_WORDS=16384
	TX_IOCTL_COALESCE_BYTES=4096
	MIN_BUFS=4
	;;
userpages_nosync)
	ALIGN=1
	CYCLIC=0
	SRAM=0
	TX_SLOT_FLOOR_BYTES=0
	USERPAGES=1
	USERPAGES_CACHE=1
	TX_MMIO_USER_PAGES=1
	TX_SKIP_CPU_SYNC=1
	TX_REUSE_DESC=0
	TX_USE_MMIO=1
	TX_MMIO_BLIND=1
	TX_MMIO_LARGE=1
	TX_MMIO_MAX_WORDS=16384
	TX_BATCH_MMIO_MAX_WORDS=16384
	TX_IOCTL_COALESCE_BYTES=4096
	MIN_BUFS=4
	;;
userpages_reuse)
	ALIGN=1
	CYCLIC=0
	SRAM=0
	TX_SLOT_FLOOR_BYTES=0
	USERPAGES=1
	USERPAGES_CACHE=1
	TX_MMIO_USER_PAGES=1
	TX_SKIP_CPU_SYNC=0
	TX_REUSE_DESC=1
	TX_USE_MMIO=1
	TX_MMIO_BLIND=1
	TX_MMIO_LARGE=1
	TX_MMIO_MAX_WORDS=16384
	TX_BATCH_MMIO_MAX_WORDS=16384
	TX_IOCTL_COALESCE_BYTES=4096
	MIN_BUFS=4
	;;
userpages_reuse_nosync)
	ALIGN=1
	CYCLIC=0
	SRAM=0
	TX_SLOT_FLOOR_BYTES=0
	USERPAGES=1
	USERPAGES_CACHE=1
	TX_MMIO_USER_PAGES=1
	TX_SKIP_CPU_SYNC=1
	TX_REUSE_DESC=1
	TX_USE_MMIO=1
	TX_MMIO_BLIND=1
	TX_MMIO_LARGE=1
	TX_MMIO_MAX_WORDS=16384
	TX_BATCH_MMIO_MAX_WORDS=16384
	TX_IOCTL_COALESCE_BYTES=4096
	MIN_BUFS=4
	;;
*)
	echo "Usage: $0 [baseline|buffered|align|aligned|optimized|best|bulk|bulkdma|sram|cyclic|userpages|userpages_nocache|userpages_nosync|userpages_reuse|userpages_reuse_nosync] [bench args...]" >&2
	echo "Set RP1_PIO_MODULE=/path/to/rp1-pio.ko to test a locally built module." >&2
	echo "Set RP1_PIO_FORCE_RELOAD=1 to force module reload instead of updating live params." >&2
	exit 2
	;;
esac

USERPAGES_MIN=${RP1_PIO_USERPAGES_MIN:-65537}
TX_SLOT_FLOOR_BYTES=${RP1_PIO_TX_SLOT_FLOOR_BYTES:-$TX_SLOT_FLOOR_BYTES}
TX_MMIO_USER_PAGES=${RP1_PIO_TX_MMIO_USER_PAGES:-$TX_MMIO_USER_PAGES}
TX_MMIO_USER_PAGES_MIN=${RP1_PIO_TX_MMIO_USER_PAGES_MIN:-16384}
TX_STREAM_USE_CYCLIC=${RP1_PIO_TX_STREAM_USE_CYCLIC:-0}
TX_STREAM_CYCLIC_PERIOD_BYTES=${RP1_PIO_TX_STREAM_CYCLIC_PERIOD_BYTES:-0}
TX_STREAM_USE_VEC=${RP1_PIO_TX_STREAM_USE_VEC:-0}
TX_STREAM_DENSE_VEC_COALESCE=${RP1_PIO_TX_STREAM_DENSE_VEC_COALESCE:-1}
TX_SKIP_CPU_SYNC=${RP1_PIO_TX_SKIP_CPU_SYNC:-$TX_SKIP_CPU_SYNC}
TX_REUSE_DESC=${RP1_PIO_TX_REUSE_DESC:-$TX_REUSE_DESC}
TX_USE_MMIO=${RP1_PIO_TX_USE_MMIO:-$TX_USE_MMIO}
TX_MMIO_BLIND=${RP1_PIO_TX_MMIO_BLIND:-$TX_MMIO_BLIND}
TX_MMIO_LARGE=${RP1_PIO_TX_MMIO_LARGE:-$TX_MMIO_LARGE}
TX_MMIO_MAX_WORDS=${RP1_PIO_TX_MMIO_MAX_WORDS:-$TX_MMIO_MAX_WORDS}
TX_BATCH_MMIO_MAX_WORDS=${RP1_PIO_TX_BATCH_MMIO_MAX_WORDS:-$TX_BATCH_MMIO_MAX_WORDS}
TX_IOCTL_COALESCE_BYTES=${RP1_PIO_TX_IOCTL_COALESCE_BYTES:-$TX_IOCTL_COALESCE_BYTES}
MIN_BUFS=${RP1_PIO_MIN_BUFS:-$MIN_BUFS}
DW_AXI_DMA_MEM_BURST_LEN=${DW_AXI_DMA_MEM_BURST_LEN:-}
DW_AXI_DMA_ARWLEN_OVERRIDE=${DW_AXI_DMA_ARWLEN_OVERRIDE:-}

if [ $# -eq 0 ]; then
	if [ -x "$DIR/rp1_pio_dma_bench" ]; then
		set -- "$DIR/rp1_pio_dma_bench" 200000000 32 65532 2 1 4194304
	elif [ -x /usr/local/bin/rp1-pio-dma-bench ]; then
		set -- /usr/local/bin/rp1-pio-dma-bench 200000000 32 65532 2 1 4194304
	else
		set -- /tmp/rp1_pio_dma_bench 200000000 32 65532 2 1 4194304
	fi
elif [ ! -x "$1" ] && ! command -v "$1" >/dev/null 2>&1; then
	if [ -x "$DIR/rp1_pio_dma_bench" ]; then
		set -- "$DIR/rp1_pio_dma_bench" "$@"
	elif [ -x /usr/local/bin/rp1-pio-dma-bench ]; then
		set -- /usr/local/bin/rp1-pio-dma-bench "$@"
	else
		set -- /tmp/rp1_pio_dma_bench "$@"
	fi
fi

load_rp1_pio() {
	PIO_MODSPEC=${RP1_PIO_MODULE:-rp1_pio}
	PIO_ARGS="tx_align_128b=$ALIGN tx_use_cyclic=$CYCLIC tx_use_sram=$SRAM tx_min_buf_count=$MIN_BUFS"

	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_slot_floor_bytes:'; then
		PIO_ARGS="$PIO_ARGS tx_slot_floor_bytes=$TX_SLOT_FLOOR_BYTES"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_use_user_pages:'; then
		PIO_ARGS="$PIO_ARGS tx_use_user_pages=$USERPAGES"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_cache_user_pages:'; then
		PIO_ARGS="$PIO_ARGS tx_cache_user_pages=$USERPAGES_CACHE"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_user_pages_min_bytes:'; then
		PIO_ARGS="$PIO_ARGS tx_user_pages_min_bytes=$USERPAGES_MIN"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_skip_cpu_sync:'; then
		PIO_ARGS="$PIO_ARGS tx_skip_cpu_sync=$TX_SKIP_CPU_SYNC"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_reuse_desc:'; then
		PIO_ARGS="$PIO_ARGS tx_reuse_desc=$TX_REUSE_DESC"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_use_mmio:'; then
		PIO_ARGS="$PIO_ARGS tx_use_mmio=$TX_USE_MMIO"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_mmio_blind:'; then
		PIO_ARGS="$PIO_ARGS tx_mmio_blind=$TX_MMIO_BLIND"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_mmio_large:'; then
		PIO_ARGS="$PIO_ARGS tx_mmio_large=$TX_MMIO_LARGE"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_mmio_max_words:'; then
		PIO_ARGS="$PIO_ARGS tx_mmio_max_words=$TX_MMIO_MAX_WORDS"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_batch_mmio_max_words:'; then
		PIO_ARGS="$PIO_ARGS tx_batch_mmio_max_words=$TX_BATCH_MMIO_MAX_WORDS"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_ioctl_coalesce_bytes:'; then
		PIO_ARGS="$PIO_ARGS tx_ioctl_coalesce_bytes=$TX_IOCTL_COALESCE_BYTES"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_mmio_user_pages:'; then
		PIO_ARGS="$PIO_ARGS tx_mmio_user_pages=$TX_MMIO_USER_PAGES"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_mmio_user_pages_min_bytes:'; then
		PIO_ARGS="$PIO_ARGS tx_mmio_user_pages_min_bytes=$TX_MMIO_USER_PAGES_MIN"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_stream_use_cyclic:'; then
		PIO_ARGS="$PIO_ARGS tx_stream_use_cyclic=$TX_STREAM_USE_CYCLIC"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_stream_cyclic_period_bytes:'; then
		PIO_ARGS="$PIO_ARGS tx_stream_cyclic_period_bytes=$TX_STREAM_CYCLIC_PERIOD_BYTES"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_stream_use_vec:'; then
		PIO_ARGS="$PIO_ARGS tx_stream_use_vec=$TX_STREAM_USE_VEC"
	fi
	if modinfo -p "$PIO_MODSPEC" 2>/dev/null | grep -q '^tx_stream_dense_vec_coalesce:'; then
		PIO_ARGS="$PIO_ARGS tx_stream_dense_vec_coalesce=$TX_STREAM_DENSE_VEC_COALESCE"
	fi

	if [ -n "${RP1_MAILBOX_MODULE:-}" ]; then
		sudo insmod "$RP1_MAILBOX_MODULE"
	else
		sudo modprobe rp1_mailbox >/dev/null 2>&1 || true
	fi

	if [ -n "${RP1_FW_MODULE:-}" ]; then
		sudo insmod "$RP1_FW_MODULE"
	else
		sudo modprobe rp1_fw >/dev/null 2>&1 || true
	fi

	sleep "${RP1_FW_SETTLE_SEC:-1}"

	if [ -n "${RP1_PIO_MODULE:-}" ]; then
		# shellcheck disable=SC2086
		sudo insmod "$RP1_PIO_MODULE" \
			$PIO_ARGS
	else
		# shellcheck disable=SC2086
		sudo modprobe rp1_pio \
			$PIO_ARGS
	fi
}

set_live_param() {
	NAME=$1
	VALUE=$2
	PARAM_PATH=/sys/module/rp1_pio/parameters/$NAME

	[ -e "$PARAM_PATH" ] || return 0
	echo "$VALUE" | sudo tee "$PARAM_PATH" >/dev/null
}

find_dw_axi_param() {
	NAME=$1

	for MOD in dw_axi_dmac_platform dw_axi_dmac; do
		PARAM_PATH=/sys/module/$MOD/parameters/$NAME
		if [ -e "$PARAM_PATH" ]; then
			printf '%s\n' "$PARAM_PATH"
			return 0
		fi
	done

	return 1
}

set_dw_axi_param() {
	NAME=$1
	VALUE=$2
	PARAM_PATH=$(find_dw_axi_param "$NAME" 2>/dev/null || true)

	[ -n "$PARAM_PATH" ] || return 0
	echo "$VALUE" | sudo tee "$PARAM_PATH" >/dev/null
}

apply_live_params() {
	set_live_param tx_align_128b "$ALIGN"
	set_live_param tx_use_cyclic "$CYCLIC"
	set_live_param tx_use_sram "$SRAM"
	set_live_param tx_slot_floor_bytes "$TX_SLOT_FLOOR_BYTES"
	set_live_param tx_use_user_pages "$USERPAGES"
	set_live_param tx_cache_user_pages "$USERPAGES_CACHE"
	set_live_param tx_user_pages_min_bytes "$USERPAGES_MIN"
	set_live_param tx_skip_cpu_sync "$TX_SKIP_CPU_SYNC"
	set_live_param tx_reuse_desc "$TX_REUSE_DESC"
	set_live_param tx_use_mmio "$TX_USE_MMIO"
	set_live_param tx_mmio_blind "$TX_MMIO_BLIND"
	set_live_param tx_mmio_large "$TX_MMIO_LARGE"
	set_live_param tx_mmio_max_words "$TX_MMIO_MAX_WORDS"
	set_live_param tx_batch_mmio_max_words "$TX_BATCH_MMIO_MAX_WORDS"
	set_live_param tx_ioctl_coalesce_bytes "$TX_IOCTL_COALESCE_BYTES"
	set_live_param tx_mmio_user_pages "$TX_MMIO_USER_PAGES"
	set_live_param tx_mmio_user_pages_min_bytes "$TX_MMIO_USER_PAGES_MIN"
	set_live_param tx_stream_use_cyclic "$TX_STREAM_USE_CYCLIC"
	set_live_param tx_stream_cyclic_period_bytes "$TX_STREAM_CYCLIC_PERIOD_BYTES"
	set_live_param tx_stream_use_vec "$TX_STREAM_USE_VEC"
	set_live_param tx_stream_dense_vec_coalesce "$TX_STREAM_DENSE_VEC_COALESCE"
	set_live_param tx_min_buf_count "$MIN_BUFS"

	if [ -n "$DW_AXI_DMA_MEM_BURST_LEN" ]; then
		set_dw_axi_param mem_burst_len "$DW_AXI_DMA_MEM_BURST_LEN"
	fi
	if [ -n "$DW_AXI_DMA_ARWLEN_OVERRIDE" ]; then
		set_dw_axi_param arwlen_override "$DW_AXI_DMA_ARWLEN_OVERRIDE"
	fi
}

wait_for_pio_dev() {
	for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
		[ -e /dev/pio0 ] && return 0
		sleep 0.1
	done

	return 1
}

ensure_pio_idle() {
	[ -e /dev/pio0 ] || return 0
	command -v fuser >/dev/null 2>&1 || return 0

	HOLDERS=$(sudo fuser /dev/pio0 2>/dev/null || true)
	[ -z "$HOLDERS" ] && return 0

	echo "/dev/pio0 is busy (PIDs: $HOLDERS). Wait for the other benchmark thread to finish before running mode=$MODE." >&2
	exit 1
}

reload_rp1_pio_stack() {
	sudo modprobe -r pwm_pio_rp1 2>/dev/null || true
	sudo modprobe -r ws2812_pio_rp1 2>/dev/null || true
	sudo modprobe -r rp1_pio 2>/dev/null || true
	sudo modprobe -r rp1_fw 2>/dev/null || true
	if [ "${UNLOAD_RP1_ADC:-0}" = "1" ]; then
		sudo modprobe -r rp1_adc 2>/dev/null || true
	fi
	sudo modprobe -r rp1_mailbox 2>/dev/null || true
	load_rp1_pio
}

ensure_rp1_pio() {
	if [ -n "${RP1_PIO_FORCE_RELOAD:-}" ] || [ -n "${RP1_PIO_MODULE:-}" ] || [ -n "${RP1_FW_MODULE:-}" ] || [ -n "${RP1_MAILBOX_MODULE:-}" ] || [ ! -d /sys/module/rp1_pio ]; then
		for _ in 1 2 3; do
			reload_rp1_pio_stack
			if wait_for_pio_dev; then
				break
			fi
			sleep 1
		done
	else
		if ! wait_for_pio_dev; then
			for _ in 1 2 3; do
				reload_rp1_pio_stack
				if wait_for_pio_dev; then
					break
				fi
				sleep 1
			done
		fi
	fi

	if ! wait_for_pio_dev; then
		echo "timed out waiting for /dev/pio0 while preparing rp1_pio" >&2
		exit 1
	fi

	apply_live_params

	if ! wait_for_pio_dev; then
		echo "timed out waiting for /dev/pio0 after updating rp1_pio params" >&2
		exit 1
	fi
}

ensure_pio_idle
ensure_rp1_pio
ensure_pio_idle

ALIGN_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_align_128b)
CYCLIC_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_use_cyclic)
SRAM_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_use_sram)
USERPAGES_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_use_user_pages 2>/dev/null || echo "")
USERPAGES_CACHE_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_cache_user_pages 2>/dev/null || echo "")
USERPAGES_MIN_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_user_pages_min_bytes 2>/dev/null || echo "")
TX_SLOT_FLOOR_BYTES_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_slot_floor_bytes 2>/dev/null || echo "")
TX_SKIP_CPU_SYNC_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_skip_cpu_sync 2>/dev/null || echo "")
TX_REUSE_DESC_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_reuse_desc 2>/dev/null || echo "")
TX_USE_MMIO_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_use_mmio 2>/dev/null || echo "")
TX_MMIO_BLIND_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_mmio_blind 2>/dev/null || echo "")
TX_MMIO_LARGE_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_mmio_large 2>/dev/null || echo "")
TX_MMIO_MAX_WORDS_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_mmio_max_words 2>/dev/null || echo "")
TX_BATCH_MMIO_MAX_WORDS_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_batch_mmio_max_words 2>/dev/null || echo "")
TX_MMIO_USER_PAGES_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_mmio_user_pages 2>/dev/null || echo "")
TX_MMIO_USER_PAGES_MIN_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_mmio_user_pages_min_bytes 2>/dev/null || echo "")
TX_STREAM_USE_CYCLIC_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_stream_use_cyclic 2>/dev/null || echo "")
TX_STREAM_CYCLIC_PERIOD_BYTES_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_stream_cyclic_period_bytes 2>/dev/null || echo "")
TX_STREAM_USE_VEC_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_stream_use_vec 2>/dev/null || echo "")
TX_STREAM_DENSE_VEC_COALESCE_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_stream_dense_vec_coalesce 2>/dev/null || echo "")
MIN_BUFS_ACTUAL=$(cat /sys/module/rp1_pio/parameters/tx_min_buf_count)
DW_AXI_DMA_MEM_BURST_PATH=$(find_dw_axi_param mem_burst_len 2>/dev/null || true)
DW_AXI_DMA_ARWLEN_PATH=$(find_dw_axi_param arwlen_override 2>/dev/null || true)
DW_AXI_DMA_MEM_BURST_ACTUAL=""
DW_AXI_DMA_ARWLEN_ACTUAL=""
BOOL_ALIGN=$( [ "$ALIGN" -eq 0 ] && echo N || echo Y )
BOOL_CYCLIC=$( [ "$CYCLIC" -eq 0 ] && echo N || echo Y )
BOOL_SRAM=$( [ "$SRAM" -eq 0 ] && echo N || echo Y )
BOOL_USERPAGES=$( [ "$USERPAGES" -eq 0 ] && echo N || echo Y )
BOOL_USERPAGES_CACHE=$( [ "$USERPAGES_CACHE" -eq 0 ] && echo N || echo Y )
BOOL_TX_SKIP_CPU_SYNC=$( [ "$TX_SKIP_CPU_SYNC" -eq 0 ] && echo N || echo Y )
BOOL_TX_REUSE_DESC=$( [ "$TX_REUSE_DESC" -eq 0 ] && echo N || echo Y )
BOOL_TX_USE_MMIO=$( [ "$TX_USE_MMIO" -eq 0 ] && echo N || echo Y )
BOOL_TX_MMIO_BLIND=$( [ "$TX_MMIO_BLIND" -eq 0 ] && echo N || echo Y )
BOOL_TX_MMIO_LARGE=$( [ "$TX_MMIO_LARGE" -eq 0 ] && echo N || echo Y )
BOOL_TX_MMIO_USER_PAGES=$( [ "$TX_MMIO_USER_PAGES" -eq 0 ] && echo N || echo Y )
BOOL_TX_STREAM_USE_VEC=$( [ "$TX_STREAM_USE_VEC" -eq 0 ] && echo N || echo Y )
BOOL_TX_STREAM_DENSE_VEC_COALESCE=$( [ "$TX_STREAM_DENSE_VEC_COALESCE" -eq 0 ] && echo N || echo Y )

[ -n "$DW_AXI_DMA_MEM_BURST_PATH" ] && DW_AXI_DMA_MEM_BURST_ACTUAL=$(cat "$DW_AXI_DMA_MEM_BURST_PATH")
[ -n "$DW_AXI_DMA_ARWLEN_PATH" ] && DW_AXI_DMA_ARWLEN_ACTUAL=$(cat "$DW_AXI_DMA_ARWLEN_PATH")

echo "mode=$MODE tx_align_128b=$ALIGN_ACTUAL tx_use_cyclic=$CYCLIC_ACTUAL tx_use_sram=$SRAM_ACTUAL tx_slot_floor_bytes=${TX_SLOT_FLOOR_BYTES_ACTUAL:-n/a} tx_use_user_pages=${USERPAGES_ACTUAL:-n/a} tx_cache_user_pages=${USERPAGES_CACHE_ACTUAL:-n/a} tx_skip_cpu_sync=${TX_SKIP_CPU_SYNC_ACTUAL:-n/a} tx_reuse_desc=${TX_REUSE_DESC_ACTUAL:-n/a} tx_use_mmio=${TX_USE_MMIO_ACTUAL:-n/a} tx_mmio_blind=${TX_MMIO_BLIND_ACTUAL:-n/a} tx_mmio_large=${TX_MMIO_LARGE_ACTUAL:-n/a} tx_mmio_max_words=${TX_MMIO_MAX_WORDS_ACTUAL:-n/a} tx_batch_mmio_max_words=${TX_BATCH_MMIO_MAX_WORDS_ACTUAL:-n/a} tx_mmio_user_pages=${TX_MMIO_USER_PAGES_ACTUAL:-n/a} tx_mmio_user_pages_min_bytes=${TX_MMIO_USER_PAGES_MIN_ACTUAL:-n/a} tx_stream_use_cyclic=${TX_STREAM_USE_CYCLIC_ACTUAL:-n/a} tx_stream_cyclic_period_bytes=${TX_STREAM_CYCLIC_PERIOD_BYTES_ACTUAL:-n/a} tx_stream_use_vec=${TX_STREAM_USE_VEC_ACTUAL:-n/a} tx_stream_dense_vec_coalesce=${TX_STREAM_DENSE_VEC_COALESCE_ACTUAL:-n/a} tx_user_pages_min_bytes=${USERPAGES_MIN_ACTUAL:-n/a} tx_min_buf_count=$MIN_BUFS_ACTUAL dw_axi_mem_burst_len=${DW_AXI_DMA_MEM_BURST_ACTUAL:-n/a} dw_axi_arwlen_override=${DW_AXI_DMA_ARWLEN_ACTUAL:-n/a}" >&2

if [ "$ALIGN_ACTUAL" != "$BOOL_ALIGN" ] || [ "$CYCLIC_ACTUAL" != "$BOOL_CYCLIC" ] || \
   [ "$SRAM_ACTUAL" != "$BOOL_SRAM" ] || \
   { [ -n "$USERPAGES_ACTUAL" ] && [ "$USERPAGES_ACTUAL" != "$BOOL_USERPAGES" ]; } || \
   { [ -n "$USERPAGES_CACHE_ACTUAL" ] && [ "$USERPAGES_CACHE_ACTUAL" != "$BOOL_USERPAGES_CACHE" ]; } || \
   { [ -n "$TX_SKIP_CPU_SYNC_ACTUAL" ] && [ "$TX_SKIP_CPU_SYNC_ACTUAL" != "$BOOL_TX_SKIP_CPU_SYNC" ]; } || \
   { [ -n "$TX_REUSE_DESC_ACTUAL" ] && [ "$TX_REUSE_DESC_ACTUAL" != "$BOOL_TX_REUSE_DESC" ]; } || \
   { [ -n "$TX_USE_MMIO_ACTUAL" ] && [ "$TX_USE_MMIO_ACTUAL" != "$BOOL_TX_USE_MMIO" ]; } || \
   { [ -n "$TX_MMIO_BLIND_ACTUAL" ] && [ "$TX_MMIO_BLIND_ACTUAL" != "$BOOL_TX_MMIO_BLIND" ]; } || \
   { [ -n "$TX_MMIO_LARGE_ACTUAL" ] && [ "$TX_MMIO_LARGE_ACTUAL" != "$BOOL_TX_MMIO_LARGE" ]; } || \
   { [ -n "$TX_MMIO_MAX_WORDS_ACTUAL" ] && [ "$TX_MMIO_MAX_WORDS_ACTUAL" != "$TX_MMIO_MAX_WORDS" ]; } || \
   { [ -n "$TX_BATCH_MMIO_MAX_WORDS_ACTUAL" ] && [ "$TX_BATCH_MMIO_MAX_WORDS_ACTUAL" != "$TX_BATCH_MMIO_MAX_WORDS" ]; } || \
   { [ -n "$TX_MMIO_USER_PAGES_ACTUAL" ] && [ "$TX_MMIO_USER_PAGES_ACTUAL" != "$BOOL_TX_MMIO_USER_PAGES" ]; } || \
   { [ -n "$TX_MMIO_USER_PAGES_MIN_ACTUAL" ] && [ "$TX_MMIO_USER_PAGES_MIN_ACTUAL" != "$TX_MMIO_USER_PAGES_MIN" ]; } || \
   { [ -n "$TX_STREAM_USE_VEC_ACTUAL" ] && [ "$TX_STREAM_USE_VEC_ACTUAL" != "$BOOL_TX_STREAM_USE_VEC" ]; } || \
   { [ -n "$TX_STREAM_DENSE_VEC_COALESCE_ACTUAL" ] && [ "$TX_STREAM_DENSE_VEC_COALESCE_ACTUAL" != "$BOOL_TX_STREAM_DENSE_VEC_COALESCE" ]; } || \
   { [ -n "$USERPAGES_MIN_ACTUAL" ] && [ "$USERPAGES_MIN_ACTUAL" != "$USERPAGES_MIN" ]; } || \
   { [ -n "$DW_AXI_DMA_MEM_BURST_LEN" ] && [ -n "$DW_AXI_DMA_MEM_BURST_ACTUAL" ] && [ "$DW_AXI_DMA_MEM_BURST_ACTUAL" != "$DW_AXI_DMA_MEM_BURST_LEN" ]; } || \
   { [ -n "$DW_AXI_DMA_ARWLEN_OVERRIDE" ] && [ -n "$DW_AXI_DMA_ARWLEN_ACTUAL" ] && [ "$DW_AXI_DMA_ARWLEN_ACTUAL" != "$DW_AXI_DMA_ARWLEN_OVERRIDE" ]; } || \
   [ "$MIN_BUFS_ACTUAL" != "$MIN_BUFS" ]; then
	echo "Requested rp1_pio params were not applied; aborting benchmark to avoid misleading results." >&2
	exit 1
fi

exec "$@"
