#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later

set -eu

OUTFILE=${1:-"./rp1-bench-$(date +%Y%m%d-%H%M%S).jsonl"}

PIO_DMA_MODES=${PIO_DMA_MODES:-"baseline buffered aligned sram cyclic userpages userpages_nocache userpages_nosync userpages_reuse userpages_reuse_nosync"}
PWM_MODES=${PWM_MODES:-"baseline latest-only restart-only optimized"}
PIO_DMA_ARGS=${PIO_DMA_ARGS:-"200000000 32 65532 2 1 4194304"}
PIO_MAILBOX_ARGS=${PIO_MAILBOX_ARGS:-"40000 2000 /dev/pio0"}
RP1_PWM_ARGS=${RP1_PWM_ARGS:-"10000000 2"}
PWM_GPIO=${PWM_GPIO:-4}
MAILBOX_BASELINE=${MAILBOX_BASELINE:-}
MAILBOX_PATCHED=${MAILBOX_PATCHED:-}
HOSTNAME=$(hostname)
KERNEL=$(uname -r)
TIMESTAMP=$(date -Is)

DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
PWM_DIR=$DIR/../pwm
REPO_ROOT=$(CDPATH= cd -- "$DIR/../.." && pwd)
GIT_HEAD=$(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)
GIT_DIRTY=$(git -C "$REPO_ROOT" status --short --untracked-files=no 2>/dev/null | wc -l | tr -d ' ')

find_pwm_chip() {
	for chip in /sys/class/pwm/pwmchip*; do
		[ -e "$chip/device/of_node/compatible" ] || continue
		if grep -aq "raspberrypi,pwm-pio-rp1" "$chip/device/of_node/compatible"; then
			printf '%s\n' "$chip"
			return 0
		fi
	done
	return 1
}

wrap_json() {
	SUITE=$1
	MODE=$2
	SPEC=$3
	RESULT=$4

	printf '{"host":"%s","kernel":"%s","suite":"%s","mode":"%s","spec":"%s","result":%s}\n' \
		"$HOSTNAME" "$KERNEL" "$SUITE" "$MODE" "$SPEC" "$RESULT" >>"$OUTFILE"
}

run_pio_dma() {
	for mode in $PIO_DMA_MODES; do
		echo "running pio_dma mode=$mode" >&2
		result=$("$DIR/rp1_pio_bench_mode.sh" "$mode" "$DIR/rp1_pio_dma_bench" $PIO_DMA_ARGS)
		wrap_json pio_dma "$mode" "${RP1_PIO_MODULE:-installed}" "$result"
	done
}

run_mailbox() {
	if [ -z "$MAILBOX_BASELINE" ] || [ -z "$MAILBOX_PATCHED" ]; then
		echo "skipping mailbox A/B (set MAILBOX_BASELINE and MAILBOX_PATCHED to module trees or installed)" >&2
		return 0
	fi

	for spec in "$MAILBOX_BASELINE" "$MAILBOX_PATCHED"; do
		if [ "$spec" = "$MAILBOX_BASELINE" ]; then
			mode=baseline
		else
			mode=patched
		fi
		echo "running mailbox mode=$mode spec=$spec" >&2
		result=$("$DIR/rp1_pio_mailbox_mode.sh" "$spec" "$DIR/rp1_pio_mailbox_bench" $PIO_MAILBOX_ARGS)
		wrap_json mailbox "$mode" "$spec" "$result"
	done
}

run_pwm() {
	chip=${RP1_PWM_CHIP:-}

	if [ -z "$chip" ]; then
		chip=$(find_pwm_chip || true)
	fi
	if [ -z "$chip" ]; then
		echo "skipping pwm (no raspberrypi,pwm-pio-rp1 chip found)" >&2
		return 0
	fi

	for mode in $PWM_MODES; do
		echo "running pwm mode=$mode chip=$chip" >&2
		"$PWM_DIR/rp1_pio_pwm_mode.sh" "$mode" "$PWM_GPIO" >/dev/null
		result=$(sudo "$PWM_DIR/rp1_pio_pwm_sysfs_bench" "$chip" $RP1_PWM_ARGS)
		wrap_json pwm_sysfs "$mode" "${RP1_PWM_PIO_MODULE:-installed}" "$result"
	done
}

ensure_binaries() {
	echo "building tools/pio benchmarks" >&2
	make -C "$DIR"
	echo "building tools/pwm benchmarks" >&2
	make -C "$PWM_DIR"
}

: >"$OUTFILE"
ensure_binaries
printf '{"host":"%s","kernel":"%s","suite":"metadata","mode":"start","spec":"%s","result":{"timestamp":"%s","git_head":"%s","git_dirty_paths":%s}}\n' \
	"$HOSTNAME" "$KERNEL" "$REPO_ROOT" "$TIMESTAMP" "$GIT_HEAD" "$GIT_DIRTY" >>"$OUTFILE"
run_pio_dma
run_mailbox
run_pwm

echo "wrote $OUTFILE" >&2
