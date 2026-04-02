#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later

set -eu

DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)

if [ $# -lt 2 ]; then
	echo "Usage: $0 <baseline-module-tree|installed> <patched-module-tree|installed> [iterations] [warmup] [device]" >&2
	exit 2
fi

BASELINE_SPEC=$1
PATCHED_SPEC=$2
ITERS=${3:-40000}
WARMUP=${4:-2000}
DEVNODE=${5:-/dev/pio0}

if [ -x "$DIR/rp1_pio_mailbox_bench" ]; then
	BENCH="$DIR/rp1_pio_mailbox_bench"
elif [ -x /tmp/rp1_pio_mailbox_bench ]; then
	BENCH=/tmp/rp1_pio_mailbox_bench
else
	echo "error: rp1_pio_mailbox_bench not found" >&2
	echo "build with: make -C tools/pio rp1_pio_mailbox_bench" >&2
	exit 1
fi

run_one() {
	LABEL=$1
	SPEC=$2

	echo "=== $LABEL ===" >&2
	"$DIR/rp1_pio_mailbox_mode.sh" "$SPEC" \
		"$BENCH" "$ITERS" "$WARMUP" "$DEVNODE"
}

run_one baseline "$BASELINE_SPEC"
run_one patched "$PATCHED_SPEC"
