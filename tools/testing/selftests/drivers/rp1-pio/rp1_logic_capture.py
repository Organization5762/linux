#!/usr/bin/env python3
"""Capture and export the seven wired HUB75 lines with Saleae Logic 2."""

import argparse
import os
import socket
import subprocess
import sys
import time
from pathlib import Path


DEFAULT_CHANNELS = [0, 1, 2, 3, 4, 5, 6]
DEFAULT_SAMPLE_RATE = 250_000_000
DEFAULT_THRESHOLD = 1.8
COMMON_APP_PATHS = (
    Path("/Applications/Logic 2.app"),
    Path("/Applications/Logic.app"),
    Path.home() / "Applications/Logic 2.app",
    Path.home() / "Applications/Logic.app",
)
SIGNALS_BY_CHANNEL = {
    0: "CLK",
    1: "LAT",
    2: "OE",
    3: "A",
    4: "B",
    5: "C",
    6: "D",
}


def stats_map_arg(channels):
    pairs = []
    for csv_column, channel in enumerate(channels):
        signal = SIGNALS_BY_CHANNEL.get(channel)
        if signal:
            pairs.append(f"{signal}:{csv_column}")
    signals = {item.split(":", 1)[0] for item in pairs}
    if not {"CLK", "LAT"} <= signals:
        return None
    return ",".join(pairs)


def load_saleae_automation():
    try:
        from saleae import automation
    except ModuleNotFoundError as exc:
        print(
            "detail=Python package 'saleae' is not installed in the selected "
            "capture interpreter",
            file=sys.stderr,
        )
        raise exc
    return automation


def installed_logic_apps():
    return [path for path in COMMON_APP_PATHS if path.exists()]


def print_preflight(port: int) -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(1.0)
    try:
        if sock.connect_ex(("127.0.0.1", port)) != 0:
            apps = installed_logic_apps()
            print(f"saleae_automation=DOWN port={port}")
            if apps:
                print(
                    "logic_app_candidates="
                    + ",".join(str(path) for path in apps)
                )
                print(
                    "detail=Logic app found locally but automation port is closed",
                    file=sys.stderr,
                )
            else:
                print("logic_app_candidates=none")
                print(
                    "detail=No Logic 2 app found in common local install paths",
                    file=sys.stderr,
                )
            return 1
    finally:
        sock.close()

    try:
        automation = load_saleae_automation()
        manager = automation.Manager.connect(port=port, connect_timeout_seconds=5.0)
    except ModuleNotFoundError:
        print(f"saleae_automation=DOWN port={port}")
        apps = installed_logic_apps()
        print(
            "logic_app_candidates="
            + (",".join(str(path) for path in apps) if apps else "none")
        )
        return 1
    except Exception as exc:
        print(f"saleae_automation=ERROR port={port} error={exc}", file=sys.stderr)
        return 1

    try:
        devices = manager.get_devices()
        if not devices:
            print(f"saleae_automation=UP port={port}")
            print("saleae_devices=0")
            print("detail=Automation server reachable but no Saleae devices found",
                  file=sys.stderr)
            return 1
        print(f"saleae_automation=UP port={port}")
        print(f"saleae_devices={len(devices)}")
        for index, device in enumerate(devices):
            print(f"saleae_device_{index}={device.device_id}")
        return 0
    finally:
        manager.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("outdir", help="directory for .sal, digital.csv and stats.txt")
    parser.add_argument("--seconds", type=float, default=0.005)
    parser.add_argument("--sample-rate", type=int, default=DEFAULT_SAMPLE_RATE)
    parser.add_argument("--rows", type=int, default=32)
    parser.add_argument("--planes", type=int, default=11)
    parser.add_argument("--panels", type=int, default=4)
    parser.add_argument("--target-aggregate-fps", type=float, default=1200.0)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--channels", default=",".join(str(ch) for ch in DEFAULT_CHANNELS),
                        help="comma-separated Saleae digital channels to capture")
    parser.add_argument("--port", type=int, default=10430)
    parser.add_argument("--device-id")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--preflight", action="store_true",
                        help="only verify Logic automation/app/device availability")
    args = parser.parse_args()
    channels = [int(item) for item in args.channels.split(",") if item != ""]

    if args.preflight:
        return print_preflight(args.port)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    automation = load_saleae_automation()
    manager = automation.Manager.connect(port=args.port, connect_timeout_seconds=5.0)
    try:
        devices = manager.get_devices()
        if not devices:
            print("no Saleae devices found", file=sys.stderr)
            return 1
        device_id = args.device_id or devices[0].device_id

        dev_cfg = automation.LogicDeviceConfiguration(
            enabled_digital_channels=channels,
            digital_sample_rate=args.sample_rate,
            digital_threshold_volts=args.threshold,
        )
        cap_cfg = automation.CaptureConfiguration(
            buffer_size_megabytes=1024,
            capture_mode=automation.TimedCaptureMode(duration_seconds=args.seconds),
        )

        capture = manager.start_capture(
            device_id=device_id,
            device_configuration=dev_cfg,
            capture_configuration=cap_cfg,
        )
        try:
            capture.wait()
            if not args.no_save:
                capture.save_capture(str(outdir / "capture.sal"))
            capture.export_raw_data_csv(str(outdir), digital_channels=channels)
        finally:
            capture.close()
    finally:
        manager.close()

    csv_path = outdir / "digital.csv"
    stats_path = outdir / "stats.txt"
    (outdir / "channels.txt").write_text(
        "channels=" + ",".join(str(ch) for ch in channels) + "\n"
    )
    stats_map = stats_map_arg(channels)
    if csv_path.exists() and stats_map:
        stats = subprocess.check_output(
            [
                sys.executable,
                str(Path(__file__).with_name("rp1_logic_csv_stats.py")),
                str(csv_path),
                "--rows",
                str(args.rows),
                "--planes",
                str(args.planes),
                "--panels",
                str(args.panels),
                "--target-aggregate-fps",
                str(args.target_aggregate_fps),
                "--map",
                stats_map,
            ],
            text=True,
        )
        stats_path.write_text(stats)
        print(stats, end="")

    print(f"capture_dir={outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
