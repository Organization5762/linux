#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later

set -eu

DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)

SPEC=${1:-installed}
shift || true

if [ $# -eq 0 ]; then
	if [ -x "$DIR/rp1_pio_mailbox_bench" ]; then
		set -- "$DIR/rp1_pio_mailbox_bench" 40000 2000 /dev/pio0
	else
		set -- /tmp/rp1_pio_mailbox_bench 40000 2000 /dev/pio0
	fi
fi

modtree_path() {
	printf '%s/%s' "$SPEC" "$1"
}

pio_args_for() {
	MODSPEC=$1
	ARGS="tx_align_128b=Y tx_use_cyclic=N"

	if modinfo -p "$MODSPEC" 2>/dev/null | grep -q '^tx_use_sram:'; then
		ARGS="$ARGS tx_use_sram=Y"
	fi

	printf '%s' "$ARGS"
}

unload_stack() {
	if [ -e /sys/bus/platform/drivers/pwm-pio-rp1/pwm_pio@4 ]; then
		echo pwm_pio@4 | sudo tee /sys/bus/platform/drivers/pwm-pio-rp1/unbind >/dev/null || true
	fi

	# Avoid bulk modprobe -r; unload one-by-one to sidestep occasional crashes.
	sudo modprobe -r rp1_pio 2>/dev/null || true
	sudo modprobe -r pwm_pio_rp1 2>/dev/null || true
	sudo modprobe -r ws2812_pio_rp1 2>/dev/null || true
	sudo modprobe -r rp1_fw 2>/dev/null || true
	# Some images have unstable rp1_adc unload paths; keep this opt-in.
	if [ "${UNLOAD_RP1_ADC:-0}" = "1" ]; then
		sudo modprobe -r rp1_adc 2>/dev/null || true
	fi
	sudo modprobe -r rp1_mailbox 2>/dev/null || true
}

wait_for_pio_dev() {
	for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
		[ -e /dev/pio0 ] && return 0
		sleep 0.1
	done

	return 1
}

load_installed() {
	PIO_ARGS=$(pio_args_for rp1_pio)

	sudo modprobe rp1_mailbox
	sudo modprobe rp1_fw
	sleep "${RP1_FW_SETTLE_SEC:-1}"
	# shellcheck disable=SC2086
	sudo modprobe rp1_pio $PIO_ARGS
}

load_from_tree() {
	RP1_MAILBOX_KO=$(modtree_path drivers/mailbox/rp1-mailbox.ko)
	RP1_FW_KO=$(modtree_path drivers/firmware/rp1-fw.ko)
	RP1_PIO_KO=$(modtree_path drivers/misc/rp1-pio.ko)
	PIO_ARGS=$(pio_args_for "$RP1_PIO_KO")

	if [ ! -f "$RP1_MAILBOX_KO" ] || [ ! -f "$RP1_FW_KO" ]; then
		echo "error: expected $SPEC to contain drivers/mailbox/rp1-mailbox.ko and drivers/firmware/rp1-fw.ko" >&2
		exit 1
	fi

	sudo insmod "$RP1_MAILBOX_KO"
	sudo insmod "$RP1_FW_KO"
	sleep "${RP1_FW_SETTLE_SEC:-1}"
	if [ -f "$RP1_PIO_KO" ]; then
		# shellcheck disable=SC2086
		sudo insmod "$RP1_PIO_KO" $PIO_ARGS
	else
		# shellcheck disable=SC2086
		sudo modprobe rp1_pio $PIO_ARGS
	fi
}

unload_stack

for _ in 1 2 3; do
	if [ "$SPEC" = installed ]; then
		load_installed
	else
		load_from_tree
	fi

	if wait_for_pio_dev; then
		break
	fi

	unload_stack
	sleep 1
done

if [ ! -e /dev/pio0 ]; then
	echo "timed out waiting for /dev/pio0 while loading $SPEC" >&2
	exit 1
fi

echo "spec=$SPEC rp1_mailbox_loaded=$(grep -c '^rp1_mailbox ' /proc/modules || true) rp1_fw_loaded=$(grep -c '^rp1_fw ' /proc/modules || true) rp1_pio_loaded=$(grep -c '^rp1_pio ' /proc/modules || true)" >&2
exec "$@"
