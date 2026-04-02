#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later

set -eu

OUTFILE=${1:-/tmp/rp1-capture-$(date +%Y%m%d-%H%M%S).jsonl}
SAMPLES=${SAMPLES:-3}
DMA_DURATION=${DMA_DURATION:-0.5}
DMA_DATA_BYTES=${DMA_DATA_BYTES:-4194304}
DMA_FREQ=${DMA_FREQ:-200000000}
DMA_OUT_COUNT=${DMA_OUT_COUNT:-32}
DMA_XFER_SIZE=${DMA_XFER_SIZE:-65532}
DMA_BUF_COUNT=${DMA_BUF_COUNT:-1}
MAILBOX_ITERS=${MAILBOX_ITERS:-5000}
PWM_GPIO=${PWM_GPIO:-4}
PWM_PERIOD_NS=${PWM_PERIOD_NS:-10000000}
PWM_DURATION=${PWM_DURATION:-0.5}
RP1_MAILBOX_MODULE=${RP1_MAILBOX_MODULE:-}
RP1_FW_MODULE=${RP1_FW_MODULE:-}
RP1_PIO_MODULE=${RP1_PIO_MODULE:-}
RP1_PWM_PIO_MODULE=${RP1_PWM_PIO_MODULE:-}

DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
REPO_ROOT=$(CDPATH= cd -- "$DIR/../.." && pwd)
PWM_DIR=$REPO_ROOT/tools/pwm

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
		tail -n 1 "$TMP_STDOUT"
		return 0
	fi
	return 1
}

wait_for_path() {
	PATH_TO_WAIT=$1
	TRIES=${2:-100}

	while [ "$TRIES" -gt 0 ]; do
		if [ -e "$PATH_TO_WAIT" ]; then
			return 0
		fi
		TRIES=$((TRIES - 1))
		sleep 0.1
	done

	echo "timed out waiting for $PATH_TO_WAIT" >&2
	return 1
}

load_module() {
	MODULE_NAME=$1
	MODULE_PATH=$2
	shift 2

	if [ -n "$MODULE_PATH" ]; then
		sudo insmod "$MODULE_PATH" "$@"
	else
		sudo modprobe "$MODULE_NAME" "$@"
	fi
}

load_rp1_stack() {
	sudo dtoverlay -l 2>/dev/null | awk '/pwm-pio/ { sub(/:$/, "", $1); print $1 }' |
	while read -r OVERLAY_ID; do
		[ -n "$OVERLAY_ID" ] || continue
		sudo dtoverlay -r "$OVERLAY_ID" >/dev/null 2>&1 || true
	done

	sudo modprobe -r pwm_pio_rp1 >/dev/null 2>&1 || true
	sudo modprobe -r ws2812_pio_rp1 >/dev/null 2>&1 || true
	sudo modprobe -r rp1_pio >/dev/null 2>&1 || true
	sudo modprobe -r rp1_fw >/dev/null 2>&1 || true
	if [ "${UNLOAD_RP1_ADC:-0}" = "1" ]; then
		sudo modprobe -r rp1_adc >/dev/null 2>&1 || true
	fi
	sudo modprobe -r rp1_mailbox >/dev/null 2>&1 || true

	load_module rp1_mailbox "$RP1_MAILBOX_MODULE"
	load_module rp1_fw "$RP1_FW_MODULE"
	sleep "${RP1_FW_SETTLE_SEC:-1}"
	load_module rp1_pio "$RP1_PIO_MODULE"
	wait_for_path /dev/pio0
}

set_pio_params() {
	ALIGN=$1
	MINBUFS=$2
	SRAM=$3
	CYCLIC=$4
	USERPAGES=$5
	USERPAGES_CACHE=$6
	TX_SKIP_CPU_SYNC=$7
	TX_REUSE_DESC=$8
	USERPAGES_MIN=$9

	printf '%s\n' "$ALIGN" | sudo tee /sys/module/rp1_pio/parameters/tx_align_128b >/dev/null
	printf '%s\n' "$MINBUFS" | sudo tee /sys/module/rp1_pio/parameters/tx_min_buf_count >/dev/null
	printf '%s\n' "$SRAM" | sudo tee /sys/module/rp1_pio/parameters/tx_use_sram >/dev/null
	printf '%s\n' "$CYCLIC" | sudo tee /sys/module/rp1_pio/parameters/tx_use_cyclic >/dev/null
	if [ -e /sys/module/rp1_pio/parameters/tx_use_user_pages ]; then
		printf '%s\n' "$USERPAGES" | sudo tee /sys/module/rp1_pio/parameters/tx_use_user_pages >/dev/null
	fi
	if [ -e /sys/module/rp1_pio/parameters/tx_cache_user_pages ]; then
		printf '%s\n' "$USERPAGES_CACHE" | sudo tee /sys/module/rp1_pio/parameters/tx_cache_user_pages >/dev/null
	fi
	if [ -e /sys/module/rp1_pio/parameters/tx_skip_cpu_sync ]; then
		printf '%s\n' "$TX_SKIP_CPU_SYNC" | sudo tee /sys/module/rp1_pio/parameters/tx_skip_cpu_sync >/dev/null
	fi
	if [ -e /sys/module/rp1_pio/parameters/tx_reuse_desc ]; then
		printf '%s\n' "$TX_REUSE_DESC" | sudo tee /sys/module/rp1_pio/parameters/tx_reuse_desc >/dev/null
	fi
	if [ -e /sys/module/rp1_pio/parameters/tx_user_pages_min_bytes ]; then
		printf '%s\n' "$USERPAGES_MIN" | sudo tee /sys/module/rp1_pio/parameters/tx_user_pages_min_bytes >/dev/null
	fi
	sleep 0.2
}

capture_dma_mode() {
	MODE=$1
	ALIGN=$2
	MINBUFS=$3
	SRAM=$4
	CYCLIC=$5
	USERPAGES=${6:-N}
	USERPAGES_CACHE=${7:-N}
	TX_SKIP_CPU_SYNC=${8:-N}
	TX_REUSE_DESC=${9:-N}
	USERPAGES_MIN=${RP1_PIO_USERPAGES_MIN:-262144}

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

capture_pwm_mode() {
	MODE=$1
	if ! env \
		RP1_MAILBOX_MODULE="$RP1_MAILBOX_MODULE" \
		RP1_FW_MODULE="$RP1_FW_MODULE" \
		RP1_PIO_MODULE="$RP1_PIO_MODULE" \
		RP1_PWM_PIO_MODULE="$RP1_PWM_PIO_MODULE" \
		"$PWM_DIR/rp1_pio_pwm_mode.sh" "$MODE" "$PWM_GPIO" >"$TMP_STDOUT" 2>"$TMP_STDERR"; then
		append_json "{\"bench\":\"pwm\",\"mode\":\"$MODE\",\"error\":{\"stdout\":$(json_quote_file "$TMP_STDOUT"),\"stderr\":$(json_quote_file "$TMP_STDERR")}}"
		return
	fi

	for SAMPLE in $(seq 1 "$SAMPLES"); do
		if JSON=$(run_json sudo "$PWM_DIR/rp1_pio_pwm_sysfs_bench" /sys/class/pwm/pwmchip0 "$PWM_PERIOD_NS" "$PWM_DURATION"); then
			append_json "{\"bench\":\"pwm\",\"mode\":\"$MODE\",\"sample\":$SAMPLE,\"result\":$JSON}"
		else
			append_json "{\"bench\":\"pwm\",\"mode\":\"$MODE\",\"sample\":$SAMPLE,\"error\":{\"stdout\":$(json_quote_file "$TMP_STDOUT"),\"stderr\":$(json_quote_file "$TMP_STDERR")}}"
			break
		fi
	done
}

cd "$REPO_ROOT"
make -C tools/pio
make -C tools/pwm

append_json "{\"bench\":\"metadata\",\"host\":\"$(hostname)\",\"kernel\":\"$(uname -r)\",\"timestamp\":\"$(date -Is)\",\"repo\":\"$REPO_ROOT\",\"rp1_mailbox_module\":\"$RP1_MAILBOX_MODULE\",\"rp1_fw_module\":\"$RP1_FW_MODULE\",\"rp1_pio_module\":\"$RP1_PIO_MODULE\",\"rp1_pwm_module\":\"$RP1_PWM_PIO_MODULE\"}"

load_rp1_stack
capture_mailbox_mode claimed
capture_mailbox_mode fifo

capture_dma_mode baseline N 1 N N
capture_dma_mode buffered N 4 N N
capture_dma_mode aligned Y 4 N N
capture_dma_mode sram Y 4 Y N
capture_dma_mode cyclic Y 4 N Y
capture_dma_mode userpages Y 4 N N Y Y
capture_dma_mode userpages_nocache Y 4 N N Y N
capture_dma_mode userpages_nosync Y 4 N N Y Y Y
capture_dma_mode userpages_reuse Y 4 N N Y Y N Y
capture_dma_mode userpages_reuse_nosync Y 4 N N Y Y Y Y

capture_pwm_mode baseline
capture_pwm_mode latest-only
capture_pwm_mode restart-only
capture_pwm_mode optimized

printf 'wrote %s\n' "$OUTFILE" >&2
