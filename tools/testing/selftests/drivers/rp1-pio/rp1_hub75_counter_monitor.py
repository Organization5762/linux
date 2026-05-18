#!/usr/bin/env python3
"""Monitor RP1 HUB75 frame-counter stability without a Saleae capture."""

import argparse
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path


DEFAULT_TARGET = "michael@totem1.local"
DEFAULT_REMOTE_DIR = "/tmp/rp1-hacking/launch_core1"
DEFAULT_COUNTER_OFFSET = "0x80f4"
DEFAULT_STATUS_OFFSET = "0x80f0"


def ssh(target: str, command: str, *, timeout: float = 10.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=5",
            target,
            command,
        ],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
    )


def remote_sample_counters(
    target: str,
    *,
    samples: int,
    interval: float,
    warmup: float,
    status_offset: int,
    counter_offset: int,
) -> dict:
    code = f"""
import json
import mmap
import os
import struct
import time

BASE = 0x1f00400000
SIZE = 0x10000
SAMPLES = {samples}
INTERVAL = {interval!r}
WARMUP = {warmup!r}
STATUS_OFFSET = {status_offset}
COUNTER_OFFSET = {counter_offset}

def read_u32(mm, offset):
    return struct.unpack_from("<I", mm, offset)[0]

def delta(old, new):
    return (new - old) & 0xffffffff

fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
try:
    mm = mmap.mmap(fd, SIZE, flags=mmap.MAP_SHARED,
                   prot=mmap.PROT_READ | mmap.PROT_WRITE, offset=BASE)
finally:
    os.close(fd)

try:
    time.sleep(WARMUP)
    status = read_u32(mm, STATUS_OFFSET)
    previous_counter = read_u32(mm, COUNTER_OFFSET)
    previous_time = time.monotonic()
    windows = []
    for index in range(SAMPLES):
        time.sleep(INTERVAL)
        now = time.monotonic()
        counter = read_u32(mm, COUNTER_OFFSET)
        count = delta(previous_counter, counter)
        elapsed = now - previous_time
        windows.append({{
            "index": index,
            "start_counter": previous_counter,
            "end_counter": counter,
            "delta": count,
            "elapsed_s": elapsed,
            "per_panel_fps": count / elapsed if elapsed else 0.0,
            "aggregate_fps": (count / elapsed * 4.0) if elapsed else 0.0,
        }})
        previous_counter = counter
        previous_time = now
    print(json.dumps({{"status": status, "windows": windows}}))
finally:
    mm.close()
"""
    proc = ssh(target, f"sudo -n python3 -c {shlex.quote(code)}",
               timeout=warmup + interval * (samples + 1) + 20.0)
    return json.loads(proc.stdout)


def evaluate_counter_result(
    windows: list[dict],
    *,
    status: int | None,
    expect_status_magic: str | None,
    min_per_panel_fps: float,
    max_per_panel_fps: float,
    max_fps_span: float,
    runner_rc: int,
) -> tuple[list[float], float, list[str]]:
    failures = []

    if expect_status_magic and status != int(expect_status_magic, 16):
        actual = f"0x{status:08x}" if status is not None else "missing"
        failures.append(f"status {actual} != expected {int(expect_status_magic, 16):#010x}")

    if runner_rc:
        failures.append(f"runner exited rc={runner_rc}")

    rates = [item["per_panel_fps"] for item in windows]
    for item in windows:
        if item["delta"] == 0:
            failures.append(f"window {item['index']} counter stalled")
        if item["per_panel_fps"] < min_per_panel_fps:
            failures.append(
                f"window {item['index']} fps {item['per_panel_fps']:.3f} below {min_per_panel_fps:.3f}"
            )
        if item["per_panel_fps"] > max_per_panel_fps:
            failures.append(
                f"window {item['index']} fps {item['per_panel_fps']:.3f} above {max_per_panel_fps:.3f}"
            )

    fps_span = max(rates) - min(rates) if rates else 0.0
    if fps_span > max_fps_span:
        failures.append(f"fps span {fps_span:.3f} above {max_fps_span:.3f}")

    return rates, fps_span, failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate")
    parser.add_argument("--target", default=DEFAULT_TARGET)
    parser.add_argument("--remote-dir", default=DEFAULT_REMOTE_DIR)
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--interval", type=float, default=0.5)
    parser.add_argument("--warmup", type=float, default=0.4)
    parser.add_argument("--min-per-panel-fps", type=float, default=299.5)
    parser.add_argument("--max-per-panel-fps", type=float, default=302.0)
    parser.add_argument("--max-fps-span", type=float, default=1.0)
    parser.add_argument("--counter-offset", default=DEFAULT_COUNTER_OFFSET)
    parser.add_argument("--status-offset", default=DEFAULT_STATUS_OFFSET)
    parser.add_argument("--expect-status-magic")
    parser.add_argument("--remote-env", action="append", default=[])
    parser.add_argument("--output", help="write JSON results to this path")
    args = parser.parse_args()

    if args.samples < 2:
        parser.error("--samples must be at least 2")

    probe = ssh(
        args.target,
        f"test -x {shlex.quote(args.remote_dir)}/rp1_core1_launch_mem && echo ready",
    )
    if "ready" not in probe.stdout:
        print("counter_monitor=FAIL reason=launcher_missing")
        return 1

    run_seconds = args.warmup + args.interval * (args.samples + 1) + 0.8
    env_prefix = " ".join(shlex.quote(item) for item in args.remote_env)
    if env_prefix:
        env_prefix += " "
    remote_cmd = (
        f"cd {shlex.quote(args.remote_dir)} && "
        f"{env_prefix}./rp1_hub75_run_candidate.sh "
        f"{shlex.quote(args.candidate)} {run_seconds:.3f}"
    )
    runner = subprocess.Popen(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=5",
            args.target,
            remote_cmd,
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    windows = []
    status = None
    try:
        time.sleep(args.warmup)
        if runner.poll() is not None:
            output = runner.stdout.read() if runner.stdout else ""
            print(output, end="")
            print(f"counter_monitor=FAIL reason=runner_exited_early rc={runner.returncode}")
            return runner.returncode or 1

        sample = remote_sample_counters(
            args.target,
            samples=args.samples,
            interval=args.interval,
            warmup=args.warmup,
            status_offset=int(args.status_offset, 0),
            counter_offset=int(args.counter_offset, 0),
        )
        status = int(sample["status"])
        windows = sample["windows"]

        rc = runner.wait(timeout=run_seconds + 5.0)
        runner_output = runner.stdout.read() if runner.stdout else ""
    except Exception:
        runner.terminate()
        raise

    rates, fps_span, failures = evaluate_counter_result(
        windows,
        status=status,
        expect_status_magic=args.expect_status_magic,
        min_per_panel_fps=args.min_per_panel_fps,
        max_per_panel_fps=args.max_per_panel_fps,
        max_fps_span=args.max_fps_span,
        runner_rc=rc,
    )

    result = {
        "candidate": args.candidate,
        "target": args.target,
        "status": f"0x{status:08x}" if status is not None else None,
        "windows": windows,
        "summary": {
            "per_panel_fps_min": min(rates) if rates else None,
            "per_panel_fps_max": max(rates) if rates else None,
            "per_panel_fps_span": fps_span,
            "aggregate_fps_min": min(rates) * 4.0 if rates else None,
            "aggregate_fps_max": max(rates) * 4.0 if rates else None,
            "failures": failures,
            "runner_rc": rc,
        },
        "runner_output": runner_output,
    }

    if args.output:
        Path(args.output).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")

    verdict = "PASS" if not failures else "FAIL"
    print(f"counter_monitor={verdict}")
    if rates:
        print(
            "per_panel_fps="
            f"min:{min(rates):.3f} max:{max(rates):.3f} span:{fps_span:.3f}"
        )
        print(
            "aggregate_fps="
            f"min:{min(rates) * 4.0:.3f} max:{max(rates) * 4.0:.3f}"
        )
    for failure in failures:
        print(f"failure={failure}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
