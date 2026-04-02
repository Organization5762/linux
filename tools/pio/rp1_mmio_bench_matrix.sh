#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later

set -eu

OUTFILE=${1:-"./rp1-mmio-$(date +%Y%m%d-%H%M%S).jsonl"}

MMIO_SIZES=${MMIO_SIZES:-"4 8 16 32 64 128"}
MMIO_CASES=${MMIO_CASES:-"dma_only mmio8 mmio16 mmio32"}
DMA_FREQ=${DMA_FREQ:-200000000}
DMA_OUT_COUNT=${DMA_OUT_COUNT:-32}
DMA_DURATION=${DMA_DURATION:-0.25}
DMA_BUF_COUNT=${DMA_BUF_COUNT:-1}
USERPAGES_MIN=${USERPAGES_MIN:-262144}

DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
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
	TRIES=${2:-100}

	while [ "$TRIES" -gt 0 ]; do
		if [ -e "$PATH_TO_WAIT" ]; then
			return 0
		fi
		TRIES=$((TRIES - 1))
		sleep 0.1
	done

	return 1
}

ensure_pio_idle() {
	HOLDERS=$(sudo fuser /dev/pio0 2>/dev/null || true)
	[ -z "$HOLDERS" ] || {
		echo "/dev/pio0 is busy (PIDs: $HOLDERS)" >&2
		exit 1
	}
}

set_live_param() {
	NAME=$1
	VALUE=$2
	PARAM_PATH=/sys/module/rp1_pio/parameters/$NAME

	[ -e "$PARAM_PATH" ] || return 0
	printf '%s\n' "$VALUE" | sudo tee "$PARAM_PATH" >/dev/null
}

set_mmio_params() {
	USE_MMIO=$1
	MAX_WORDS=$2

	set_live_param tx_align_128b Y
	set_live_param tx_min_buf_count 4
	set_live_param tx_use_sram N
	set_live_param tx_use_cyclic N
	set_live_param tx_use_user_pages N
	set_live_param tx_cache_user_pages N
	set_live_param tx_skip_cpu_sync N
	set_live_param tx_reuse_desc N
	set_live_param tx_user_pages_min_bytes "$USERPAGES_MIN"
	set_live_param tx_use_mmio "$USE_MMIO"
	set_live_param tx_mmio_max_words "$MAX_WORDS"
	sleep 0.1
}

read_param() {
	NAME=$1
	PARAM_PATH=/sys/module/rp1_pio/parameters/$NAME
	[ -e "$PARAM_PATH" ] || return 1
	cat "$PARAM_PATH"
}

capture_case() {
	SIZE_BYTES=$1
	LABEL=$2
	USE_MMIO=$3
	MAX_WORDS=$4
	WORDS=$((SIZE_BYTES / 4))

	set_mmio_params "$USE_MMIO" "$MAX_WORDS"

	if JSON=$(run_json "$DIR/rp1_pio_dma_bench" \
		"$DMA_FREQ" "$DMA_OUT_COUNT" "$SIZE_BYTES" "$DMA_DURATION" \
		"$DMA_BUF_COUNT" "$SIZE_BYTES"); then
		CALLS_PER_SEC=$(printf '%s\n' "$JSON" | python3 -c 'import json,sys; d=json.load(sys.stdin); print((d["bytes"]/d["data_bytes"])/d["seconds"])')
		ACTUAL_USE_MMIO=$(read_param tx_use_mmio 2>/dev/null || echo "")
		ACTUAL_MAX_WORDS=$(read_param tx_mmio_max_words 2>/dev/null || echo "")
		append_json "{\"bench\":\"dma_mmio\",\"label\":\"$LABEL\",\"size_bytes\":$SIZE_BYTES,\"word_count\":$WORDS,\"requested\":{\"tx_use_mmio\":\"$USE_MMIO\",\"tx_mmio_max_words\":$MAX_WORDS},\"actual\":{\"tx_use_mmio\":\"$ACTUAL_USE_MMIO\",\"tx_mmio_max_words\":$ACTUAL_MAX_WORDS},\"result\":$JSON,\"calls_per_sec\":$CALLS_PER_SEC}"
	else
		append_json "{\"bench\":\"dma_mmio\",\"label\":\"$LABEL\",\"size_bytes\":$SIZE_BYTES,\"word_count\":$WORDS,\"requested\":{\"tx_use_mmio\":\"$USE_MMIO\",\"tx_mmio_max_words\":$MAX_WORDS},\"error\":{\"stdout\":$(json_quote_file \"$TMP_STDOUT\"),\"stderr\":$(json_quote_file \"$TMP_STDERR\")}}"
	fi
}

summarize() {
	python3 - "$OUTFILE" <<'PY'
import json, sys
from collections import defaultdict

path = sys.argv[1]
rows = []
baseline = {}
with open(path, encoding="utf-8") as handle:
    for line in handle:
        entry = json.loads(line)
        if entry.get("bench") != "dma_mmio" or "result" not in entry:
            continue
        size = entry["size_bytes"]
        label = entry["label"]
        rate = entry["result"]["rate_MiBps"]
        calls = entry["calls_per_sec"]
        if label == "dma_only":
            baseline[size] = rate
        rows.append((size, label, rate, calls, entry["actual"]))

print("size_bytes  case       calls/s     MiB/s   delta_vs_dma_only")
print("----------  ---------  ----------  ------  -----------------")
for size, label, rate, calls, actual in sorted(rows):
    base = baseline.get(size)
    delta = ((rate - base) / base * 100.0) if base else 0.0
    print(f"{size:<10}  {label:<9}  {calls:10.1f}  {rate:6.3f}  {delta:+16.1f}%")
PY
}

: >"$OUTFILE"
ensure_pio_idle
wait_for_path /dev/pio0 100

for SIZE_BYTES in $MMIO_SIZES; do
	case "$SIZE_BYTES" in
		*[!0-9]*|'') echo "invalid size: $SIZE_BYTES" >&2; exit 2 ;;
	esac
	[ $((SIZE_BYTES % 4)) -eq 0 ] || {
		echo "size must be a multiple of 4: $SIZE_BYTES" >&2
		exit 2
	}

	for CASE in $MMIO_CASES; do
		case "$CASE" in
			dma_only) USE_MMIO=N; MAX_WORDS=0 ;;
			mmio8) USE_MMIO=Y; MAX_WORDS=8 ;;
			mmio16) USE_MMIO=Y; MAX_WORDS=16 ;;
			mmio32) USE_MMIO=Y; MAX_WORDS=32 ;;
			*) echo "unknown case: $CASE" >&2; exit 2 ;;
		esac
		capture_case "$SIZE_BYTES" "$CASE" "$USE_MMIO" "$MAX_WORDS"
	done
done

summarize
echo "wrote $OUTFILE" >&2
