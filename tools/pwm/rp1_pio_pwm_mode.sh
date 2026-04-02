#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later

set -eu
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH

MODE=${1:-optimized}
GPIO=${2:-4}

case "$MODE" in
baseline)
	LATEST=0
	RESTART=0
	;;
optimized|best)
	LATEST=1
	RESTART=1
	;;
latest-only)
	LATEST=1
	RESTART=0
	;;
restart-only)
	LATEST=0
	RESTART=1
	;;
*)
	echo "Usage: $0 [baseline|optimized|latest-only|restart-only] [gpio]" >&2
	exit 2
	;;
esac

load_pwm_module() {
	if [ -n "${RP1_PWM_PIO_MODULE:-}" ]; then
		sudo insmod "$RP1_PWM_PIO_MODULE" \
			latest_level_wins=$LATEST \
			restart_on_reconfig=$RESTART
	elif modinfo -n pwm_pio_rp1 >/dev/null 2>&1; then
		sudo modprobe pwm_pio_rp1 \
			latest_level_wins=$LATEST \
			restart_on_reconfig=$RESTART
	else
		echo "error: set RP1_PWM_PIO_MODULE or install pwm_pio_rp1" >&2
		exit 1
	fi
}

load_rp1_pio_stack() {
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
		sudo insmod "$RP1_PIO_MODULE"
	else
		sudo modprobe rp1_pio >/dev/null 2>&1 || true
	fi
}

set_live_param() {
	NAME=$1
	VALUE=$2
	PARAM_PATH=/sys/module/pwm_pio_rp1/parameters/$NAME

	[ -e "$PARAM_PATH" ] || return 0
	echo "$VALUE" | sudo tee "$PARAM_PATH" >/dev/null
}

wait_for_pio_dev() {
	for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
		[ -e /dev/pio0 ] && return 0
		sleep 0.1
	done

	return 1
}

wait_for_pwm_chip() {
	for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
		for chip in /sys/class/pwm/pwmchip*; do
			[ -e "$chip/device/of_node/compatible" ] || continue
			if tr '\0' '\n' < "$chip/device/of_node/compatible" | grep -qx 'raspberrypi,pwm-pio-rp1'; then
				return 0
			fi
		done
		sleep 0.1
	done

	return 1
}

ensure_rp1_pio() {
	if [ -n "${RP1_PIO_FORCE_RELOAD:-}" ] || [ -n "${RP1_PIO_MODULE:-}" ] || [ -n "${RP1_FW_MODULE:-}" ] || [ -n "${RP1_MAILBOX_MODULE:-}" ] || [ ! -d /sys/module/rp1_pio ]; then
		for _ in 1 2 3; do
			sudo rmmod rp1_pio >/dev/null 2>&1 || true
			sudo rmmod rp1_fw >/dev/null 2>&1 || true
			sudo rmmod rp1_mailbox >/dev/null 2>&1 || true
			load_rp1_pio_stack
			if wait_for_pio_dev; then
				return
			fi
			sleep 1
		done
		echo "timed out waiting for /dev/pio0 while loading rp1_pio" >&2
		exit 1
	fi

	if wait_for_pio_dev; then
		return
	fi

	echo "rp1_pio is loaded but /dev/pio0 is missing" >&2
	exit 1
}

for chip in /sys/class/pwm/pwmchip*; do
	[ -e "$chip" ] || continue
	if [ -r "$chip/device/of_node/compatible" ] &&
	   tr '\0' '\n' < "$chip/device/of_node/compatible" | grep -qx 'raspberrypi,pwm-pio-rp1'; then
		if [ -d "$chip/pwm0" ] && [ -e "$chip/unexport" ]; then
			echo 0 | sudo tee "$chip/unexport" >/dev/null || true
		fi
	fi
done

for id in $(dtoverlay -l 2>/dev/null | awk '/pwm-pio/ { gsub(":", "", $1); print $1 }'); do
	sudo dtoverlay -r "$id"
done

for overlay in /sys/kernel/config/device-tree/overlays/*pwm-pio*; do
	[ -d "$overlay" ] || continue
	sudo rmdir "$overlay" >/dev/null 2>&1 || true
done

sudo rmmod pwm_pio_rp1 >/dev/null 2>&1 || true
ensure_rp1_pio
load_pwm_module

sudo dtoverlay pwm-pio gpio="$GPIO"
sleep 1

if ! wait_for_pwm_chip; then
	echo "timed out waiting for raspberrypi,pwm-pio-rp1 pwmchip" >&2
	exit 1
fi

set_live_param latest_level_wins "$LATEST"
set_live_param restart_on_reconfig "$RESTART"

echo "mode=$MODE gpio=$GPIO latest_level_wins=$(cat /sys/module/pwm_pio_rp1/parameters/latest_level_wins) restart_on_reconfig=$(cat /sys/module/pwm_pio_rp1/parameters/restart_on_reconfig)"
