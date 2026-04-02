#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later

set -eu

OUTFILE=${1:-"./rp1-dw-axi-$(date +%Y%m%d-%H%M%S).jsonl"}
shift || true

DW_AXI_CASES=${DW_AXI_CASES:-"default burst8 burst32 arw16 arw32 burst32_arw32"}
PIO_MODE=${PIO_MODE:-aligned}
PIO_DMA_ARGS=${PIO_DMA_ARGS:-"200000000 32 65532 0.25 1 4194304"}

DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
REPO_ROOT=$(CDPATH= cd -- "$DIR/../.." && pwd)
TMP_STDOUT=$(mktemp)
TMP_STDERR=$(mktemp)
trap 'rm -f "$TMP_STDOUT" "$TMP_STDERR"' EXIT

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

read_dw_axi_param() {
	NAME=$1
	PARAM_PATH=$(find_dw_axi_param "$NAME" 2>/dev/null || true)
	[ -n "$PARAM_PATH" ] || return 1
	cat "$PARAM_PATH"
}

json_quote_file() {
	python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))' <"$1"
}

run_case() {
	LABEL=$1
	MEM_BURST=$2
	ARWLEN=$3

	if env \
		DW_AXI_DMA_MEM_BURST_LEN="$MEM_BURST" \
		DW_AXI_DMA_ARWLEN_OVERRIDE="$ARWLEN" \
		"$DIR/rp1_pio_bench_mode.sh" "$PIO_MODE" "$DIR/rp1_pio_dma_bench" $PIO_DMA_ARGS >"$TMP_STDOUT" 2>"$TMP_STDERR"; then
		JSON=$(awk '/^\{.*\}$/ { line=$0 } END { if (line) print line; else exit 1 }' "$TMP_STDOUT")
		ACTUAL_MEM=$(read_dw_axi_param mem_burst_len 2>/dev/null || echo "")
		ACTUAL_ARW=$(read_dw_axi_param arwlen_override 2>/dev/null || echo "")
		printf '{"bench":"dma_dw_axi","label":"%s","pio_mode":"%s","requested":{"mem_burst_len":%s,"arwlen_override":%s},"actual":{"mem_burst_len":%s,"arwlen_override":%s},"result":%s}\n' \
			"$LABEL" "$PIO_MODE" "$MEM_BURST" "$ARWLEN" \
			"${ACTUAL_MEM:-null}" "${ACTUAL_ARW:-null}" "$JSON" >>"$OUTFILE"
		printf '%-14s %8.3f MiB/s (mem_burst_len=%s arwlen_override=%s)\n' \
			"$LABEL" "$(printf '%s\n' "$JSON" | python3 -c 'import json,sys; print(json.load(sys.stdin)["rate_MiBps"])')" \
			"${ACTUAL_MEM:-n/a}" "${ACTUAL_ARW:-n/a}"
	else
		printf '{"bench":"dma_dw_axi","label":"%s","pio_mode":"%s","requested":{"mem_burst_len":%s,"arwlen_override":%s},"error":{"stdout":%s,"stderr":%s}}\n' \
			"$LABEL" "$PIO_MODE" "$MEM_BURST" "$ARWLEN" \
			"$(json_quote_file "$TMP_STDOUT")" "$(json_quote_file "$TMP_STDERR")" >>"$OUTFILE"
		printf '%-14s error\n' "$LABEL" >&2
		return 1
	fi
}

ORIG_MEM=$(read_dw_axi_param mem_burst_len)
ORIG_ARW=$(read_dw_axi_param arwlen_override)
restore_defaults() {
	if [ -n "${ORIG_MEM:-}" ]; then
		printf '%s\n' "$ORIG_MEM" | sudo tee "$(find_dw_axi_param mem_burst_len)" >/dev/null
	fi
	if [ -n "${ORIG_ARW:-}" ]; then
		printf '%s\n' "$ORIG_ARW" | sudo tee "$(find_dw_axi_param arwlen_override)" >/dev/null
	fi
}
trap 'restore_defaults; rm -f "$TMP_STDOUT" "$TMP_STDERR"' EXIT

: >"$OUTFILE"

for CASE in $DW_AXI_CASES; do
	case "$CASE" in
		default) MEM_BURST=$ORIG_MEM; ARWLEN=$ORIG_ARW ;;
		burst8) MEM_BURST=8; ARWLEN=0 ;;
		burst32) MEM_BURST=32; ARWLEN=0 ;;
		arw16) MEM_BURST=$ORIG_MEM; ARWLEN=16 ;;
		arw32) MEM_BURST=$ORIG_MEM; ARWLEN=32 ;;
		burst32_arw32) MEM_BURST=32; ARWLEN=32 ;;
		*)
			echo "unknown case: $CASE" >&2
			exit 2
			;;
	esac
	run_case "$CASE" "$MEM_BURST" "$ARWLEN"
done

echo "wrote $OUTFILE" >&2
