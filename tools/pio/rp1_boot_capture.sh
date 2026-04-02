#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later

set -eu

OUTDIR=${OUTDIR:-/home/michael/rp1-boot-results}
PROFILE=${PROFILE:-boot}
SAMPLES=${SAMPLES:-1}
DMA_DURATION=${DMA_DURATION:-0.25}
DMA_DATA_BYTES=${DMA_DATA_BYTES:-4194304}
DMA_FREQ=${DMA_FREQ:-200000000}
DMA_OUT_COUNT=${DMA_OUT_COUNT:-32}
DMA_XFER_SIZE=${DMA_XFER_SIZE:-65532}
DMA_BUF_COUNT=${DMA_BUF_COUNT:-1}
DMA_MODES=${DMA_MODES:-baseline buffered aligned sram userpages userpages_nocache}
MAILBOX_ITERS=${MAILBOX_ITERS:-5000}
DMACTRL_OUT_COUNT=${DMACTRL_OUT_COUNT:-1}
DMACTRL_CAPTURE=${DMACTRL_CAPTURE:-1}
USERPAGES_MIN=${USERPAGES_MIN:-262144}
PWM_CAPTURE=${PWM_CAPTURE:-1}
PWM_GPIO=${PWM_GPIO:-4}
PWM_PERIOD_NS=${PWM_PERIOD_NS:-10000000}
PWM_DURATION=${PWM_DURATION:-0.25}
PWM_MODES=${PWM_MODES:-baseline latest-only restart-only optimized}
RP1_PWM_PIO_MODULE=${RP1_PWM_PIO_MODULE:-}

DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
REPO_ROOT=$(CDPATH= cd -- "$DIR/../.." && pwd)
PWM_DIR=$REPO_ROOT/tools/pwm
BOOT_ID=$(cat /proc/sys/kernel/random/boot_id)
STAMP=$(date +%Y%m%d-%H%M%S)
OUTFILE=${OUTFILE:-$OUTDIR/${PROFILE}-${STAMP}-$(uname -r)-${BOOT_ID}.jsonl}

TMP_STDOUT=$(mktemp)
TMP_STDERR=$(mktemp)
trap 'rm -f "$TMP_STDOUT" "$TMP_STDERR"' EXIT

append_json() {
	printf '%s\n' "$1" >>"$OUTFILE"
}

json_quote_file() {
	python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))' <"$1"
}

run_json() {
	if "$@" >"$TMP_STDOUT" 2>"$TMP_STDERR"; then
		awk '/^\{.*\}$/ { line=$0 } END { if (line) print line; else exit 1 }' "$TMP_STDOUT"
		return 0
	fi
	return 1
}

wait_for_path() {
	PATH_TO_WAIT=$1
	TRIES=${2:-200}

	while [ "$TRIES" -gt 0 ]; do
		if [ -e "$PATH_TO_WAIT" ]; then
			return 0
		fi
		TRIES=$((TRIES - 1))
		sleep 0.1
	done

	return 1
}

set_live_param() {
	NAME=$1
	VALUE=$2
	PARAM_PATH=/sys/module/rp1_pio/parameters/$NAME

	[ -e "$PARAM_PATH" ] || return 0
	printf '%s\n' "$VALUE" | sudo tee "$PARAM_PATH" >/dev/null
}

set_pio_params() {
	set_live_param tx_align_128b "$1"
	set_live_param tx_min_buf_count "$2"
	set_live_param tx_use_sram "$3"
	set_live_param tx_use_cyclic "$4"
	set_live_param tx_use_user_pages "$5"
	set_live_param tx_cache_user_pages "$6"
	set_live_param tx_skip_cpu_sync "$7"
	set_live_param tx_reuse_desc "$8"
	set_live_param tx_user_pages_min_bytes "$9"
	sleep 0.1
}

capture_mailbox_mode() {
	MODE=$1

	for SAMPLE in $(seq 1 "$SAMPLES"); do
		if JSON=$(run_json "$DIR/rp1_pio_mailbox_ping" "$MODE" "$MAILBOX_ITERS" /dev/pio0); then
			append_json "{\"bench\":\"mailbox_ping\",\"mode\":\"$MODE\",\"sample\":$SAMPLE,\"result\":$JSON}"
		else
			append_json "{\"bench\":\"mailbox_ping\",\"mode\":\"$MODE\",\"sample\":$SAMPLE,\"error\":{\"stdout\":$(json_quote_file "$TMP_STDOUT"),\"stderr\":$(json_quote_file "$TMP_STDERR")}}"
			break
		fi
	done
}

capture_dma_mode() {
	MODE=$1
	case "$MODE" in
		baseline) ALIGN=N; MINBUFS=1; SRAM=N; CYCLIC=N; USERPAGES=N; USERPAGES_CACHE=N; TX_SKIP_CPU_SYNC=N; TX_REUSE_DESC=N ;;
		buffered) ALIGN=N; MINBUFS=4; SRAM=N; CYCLIC=N; USERPAGES=N; USERPAGES_CACHE=N; TX_SKIP_CPU_SYNC=N; TX_REUSE_DESC=N ;;
		aligned) ALIGN=Y; MINBUFS=4; SRAM=N; CYCLIC=N; USERPAGES=N; USERPAGES_CACHE=N; TX_SKIP_CPU_SYNC=N; TX_REUSE_DESC=N ;;
		sram) ALIGN=Y; MINBUFS=4; SRAM=Y; CYCLIC=N; USERPAGES=N; USERPAGES_CACHE=N; TX_SKIP_CPU_SYNC=N; TX_REUSE_DESC=N ;;
		cyclic) ALIGN=Y; MINBUFS=4; SRAM=N; CYCLIC=Y; USERPAGES=N; USERPAGES_CACHE=N; TX_SKIP_CPU_SYNC=N; TX_REUSE_DESC=N ;;
		best) ALIGN=Y; MINBUFS=4; SRAM=Y; CYCLIC=Y; USERPAGES=N; USERPAGES_CACHE=N; TX_SKIP_CPU_SYNC=N; TX_REUSE_DESC=N ;;
		userpages) ALIGN=Y; MINBUFS=4; SRAM=N; CYCLIC=N; USERPAGES=Y; USERPAGES_CACHE=Y; TX_SKIP_CPU_SYNC=N; TX_REUSE_DESC=N ;;
		userpages_nocache) ALIGN=Y; MINBUFS=4; SRAM=N; CYCLIC=N; USERPAGES=Y; USERPAGES_CACHE=N; TX_SKIP_CPU_SYNC=N; TX_REUSE_DESC=N ;;
		userpages_nosync) ALIGN=Y; MINBUFS=4; SRAM=N; CYCLIC=N; USERPAGES=Y; USERPAGES_CACHE=Y; TX_SKIP_CPU_SYNC=Y; TX_REUSE_DESC=N ;;
		userpages_reuse) ALIGN=Y; MINBUFS=4; SRAM=N; CYCLIC=N; USERPAGES=Y; USERPAGES_CACHE=Y; TX_SKIP_CPU_SYNC=N; TX_REUSE_DESC=Y ;;
		userpages_reuse_nosync) ALIGN=Y; MINBUFS=4; SRAM=N; CYCLIC=N; USERPAGES=Y; USERPAGES_CACHE=Y; TX_SKIP_CPU_SYNC=Y; TX_REUSE_DESC=Y ;;
		*)
			append_json "{\"bench\":\"dma\",\"mode\":\"$MODE\",\"error\":{\"stderr\":\"unknown mode\"}}"
			return
			;;
	esac

	set_pio_params "$ALIGN" "$MINBUFS" "$SRAM" "$CYCLIC" "$USERPAGES" "$USERPAGES_CACHE" "$TX_SKIP_CPU_SYNC" "$TX_REUSE_DESC" "$USERPAGES_MIN"
	for SAMPLE in $(seq 1 "$SAMPLES"); do
		if JSON=$(run_json "$DIR/rp1_pio_dma_bench" \
			"$DMA_FREQ" "$DMA_OUT_COUNT" "$DMA_XFER_SIZE" "$DMA_DURATION" \
			"$DMA_BUF_COUNT" "$DMA_DATA_BYTES"); then
			append_json "{\"bench\":\"dma\",\"mode\":\"$MODE\",\"sample\":$SAMPLE,\"params\":{\"tx_align_128b\":\"$ALIGN\",\"tx_min_buf_count\":$MINBUFS,\"tx_use_sram\":\"$SRAM\",\"tx_use_cyclic\":\"$CYCLIC\",\"tx_use_user_pages\":\"$USERPAGES\",\"tx_cache_user_pages\":\"$USERPAGES_CACHE\",\"tx_skip_cpu_sync\":\"$TX_SKIP_CPU_SYNC\",\"tx_reuse_desc\":\"$TX_REUSE_DESC\",\"tx_user_pages_min_bytes\":$USERPAGES_MIN},\"result\":$JSON}"
		else
			append_json "{\"bench\":\"dma\",\"mode\":\"$MODE\",\"sample\":$SAMPLE,\"params\":{\"tx_align_128b\":\"$ALIGN\",\"tx_min_buf_count\":$MINBUFS,\"tx_use_sram\":\"$SRAM\",\"tx_use_cyclic\":\"$CYCLIC\",\"tx_use_user_pages\":\"$USERPAGES\",\"tx_cache_user_pages\":\"$USERPAGES_CACHE\",\"tx_skip_cpu_sync\":\"$TX_SKIP_CPU_SYNC\",\"tx_reuse_desc\":\"$TX_REUSE_DESC\",\"tx_user_pages_min_bytes\":$USERPAGES_MIN},\"error\":{\"stdout\":$(json_quote_file "$TMP_STDOUT"),\"stderr\":$(json_quote_file "$TMP_STDERR")}}"
			break
		fi
	done
}

capture_dmactrl() {
	LABEL=$1
	VALUE=$2
	VALUE_DEC=$((VALUE))

	if [ "$VALUE" = "0" ]; then
		if JSON=$(run_json "$DIR/rp1_pio_dma_bench" \
			"$DMA_FREQ" "$DMACTRL_OUT_COUNT" "$DMA_XFER_SIZE" "$DMA_DURATION" \
			"$DMA_BUF_COUNT" "$DMA_DATA_BYTES"); then
			append_json "{\"bench\":\"dma_dmactrl\",\"label\":\"$LABEL\",\"sample\":1,\"dmactrl\":0,\"dmactrl_raw\":\"0\",\"result\":$JSON}"
		else
			append_json "{\"bench\":\"dma_dmactrl\",\"label\":\"$LABEL\",\"sample\":1,\"dmactrl\":0,\"dmactrl_raw\":\"0\",\"error\":{\"stdout\":$(json_quote_file "$TMP_STDOUT"),\"stderr\":$(json_quote_file "$TMP_STDERR")}}"
		fi
	else
		if JSON=$(run_json "$DIR/rp1_pio_dma_bench" \
			"$DMA_FREQ" "$DMACTRL_OUT_COUNT" "$DMA_XFER_SIZE" "$DMA_DURATION" \
			"$DMA_BUF_COUNT" "$DMA_DATA_BYTES" "$VALUE"); then
			append_json "{\"bench\":\"dma_dmactrl\",\"label\":\"$LABEL\",\"sample\":1,\"dmactrl\":$VALUE_DEC,\"dmactrl_raw\":\"$VALUE\",\"result\":$JSON}"
		else
			append_json "{\"bench\":\"dma_dmactrl\",\"label\":\"$LABEL\",\"sample\":1,\"dmactrl\":$VALUE_DEC,\"dmactrl_raw\":\"$VALUE\",\"error\":{\"stdout\":$(json_quote_file "$TMP_STDOUT"),\"stderr\":$(json_quote_file "$TMP_STDERR")}}"
		fi
	fi
}

setup_pwm() {
	if [ "$PWM_CAPTURE" != "1" ]; then
		return 1
	fi

	sudo dtoverlay -l 2>/dev/null | awk '/pwm-pio/ { sub(/:$/, "", $1); print $1 }' |
	while read -r OVERLAY_ID; do
		[ -n "$OVERLAY_ID" ] || continue
		sudo dtoverlay -r "$OVERLAY_ID" >/dev/null 2>&1 || true
	done

	sudo modprobe -r pwm_pio_rp1 >/dev/null 2>&1 || true
	if [ -n "$RP1_PWM_PIO_MODULE" ]; then
		sudo insmod "$RP1_PWM_PIO_MODULE"
	else
		sudo modprobe pwm_pio_rp1
	fi

	sudo dtoverlay pwm-pio gpio="$PWM_GPIO"
	sleep 1
	return 0
}

capture_pwm_mode() {
	MODE=$1
	case "$MODE" in
		baseline) LATEST=0; RESTART=0 ;;
		latest-only) LATEST=1; RESTART=0 ;;
		restart-only) LATEST=0; RESTART=1 ;;
		optimized) LATEST=1; RESTART=1 ;;
		*)
			append_json "{\"bench\":\"pwm\",\"mode\":\"$MODE\",\"error\":{\"stderr\":\"unknown mode\"}}"
			return
			;;
	esac

	printf '%s\n' "$LATEST" | sudo tee /sys/module/pwm_pio_rp1/parameters/latest_level_wins >/dev/null
	printf '%s\n' "$RESTART" | sudo tee /sys/module/pwm_pio_rp1/parameters/restart_on_reconfig >/dev/null
	sleep 0.1

	for SAMPLE in $(seq 1 "$SAMPLES"); do
		if JSON=$(run_json sudo "$PWM_DIR/rp1_pio_pwm_sysfs_bench" /sys/class/pwm/pwmchip0 "$PWM_PERIOD_NS" "$PWM_DURATION"); then
			append_json "{\"bench\":\"pwm\",\"mode\":\"$MODE\",\"sample\":$SAMPLE,\"params\":{\"latest_level_wins\":$LATEST,\"restart_on_reconfig\":$RESTART},\"result\":$JSON}"
		else
			append_json "{\"bench\":\"pwm\",\"mode\":\"$MODE\",\"sample\":$SAMPLE,\"params\":{\"latest_level_wins\":$LATEST,\"restart_on_reconfig\":$RESTART},\"error\":{\"stdout\":$(json_quote_file "$TMP_STDOUT"),\"stderr\":$(json_quote_file "$TMP_STDERR")}}"
			break
		fi
	done
}

mkdir -p "$OUTDIR"
cd "$REPO_ROOT"

make -C tools/pio >/dev/null
if [ "$PWM_CAPTURE" = "1" ]; then
	make -C tools/pwm >/dev/null
fi

append_json "{\"bench\":\"metadata\",\"profile\":\"$PROFILE\",\"host\":\"$(hostname)\",\"kernel\":\"$(uname -r)\",\"boot_id\":\"$BOOT_ID\",\"timestamp\":\"$(date -Is)\",\"repo\":\"$REPO_ROOT\"}"

if ! wait_for_path /dev/pio0 300; then
	append_json "{\"bench\":\"metadata\",\"error\":{\"stderr\":\"/dev/pio0 did not appear before timeout\"}}"
	exit 1
fi

capture_mailbox_mode claimed
capture_mailbox_mode fifo

for MODE in $DMA_MODES; do
	capture_dma_mode "$MODE"
done

if [ "$DMACTRL_CAPTURE" = "1" ]; then
	set_pio_params Y 4 N N N N N N "$USERPAGES_MIN"
	capture_dmactrl kernel_default 0
	capture_dmactrl tuned 0x80000110
fi

if setup_pwm; then
	for MODE in $PWM_MODES; do
		capture_pwm_mode "$MODE"
	done
fi

printf 'wrote %s\n' "$OUTFILE" >&2
