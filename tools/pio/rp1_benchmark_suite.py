#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later

import argparse
import datetime as dt
import json
import os
import shlex
import socket
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PIO_DIR = REPO_ROOT / "tools" / "pio"
PWM_DIR = REPO_ROOT / "tools" / "pwm"
DEFAULT_USERPAGES_MIN_BYTES = 256 * 1024


class BenchError(RuntimeError):
    pass


class BenchRunner:
    def __init__(self, verbose):
        self.verbose = verbose

    def run(self, command, check=True):
        if self.verbose:
            print(f"+ {command}", file=sys.stderr)

        proc = subprocess.run(
            ["/bin/sh", "-lc", command],
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
        )

        if check and proc.returncode != 0:
            raise BenchError(self._format_failure(command, proc))

        return proc

    @staticmethod
    def _format_failure(command, proc):
        lines = [f"command failed ({proc.returncode}): {command}"]
        if proc.stdout:
            lines.append("stdout:")
            lines.append(proc.stdout.rstrip())
        if proc.stderr:
            lines.append("stderr:")
            lines.append(proc.stderr.rstrip())
        return "\n".join(lines)


def quote(value):
    return shlex.quote(str(value))


def parse_json_line(stdout):
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            return json.loads(line)
    raise BenchError("benchmark stdout did not contain a JSON result")


def summary_for(samples, key):
    values = [sample[key] for sample in samples]
    return {
        "min": min(values),
        "median": statistics.median(values),
        "mean": statistics.mean(values),
        "max": max(values),
    }


def delta_percent(value, baseline):
    if baseline == 0:
        return None
    return ((value - baseline) / baseline) * 100.0


def print_table(rows):
    widths = [max(len(str(row[idx])) for row in rows) for idx in range(len(rows[0]))]
    for index, row in enumerate(rows):
        line = "  ".join(str(cell).ljust(widths[idx]) for idx, cell in enumerate(row))
        print(line)
        if index == 0:
            print("  ".join("-" * width for width in widths))


def module_param_names(module_name):
    params_dir = Path("/sys/module") / module_name / "parameters"
    if not params_dir.is_dir():
        return set()
    return {entry.name for entry in params_dir.iterdir()}


def module_param_values(module_name):
    params_dir = Path("/sys/module") / module_name / "parameters"
    values = {}

    if not params_dir.is_dir():
        return values

    for entry in sorted(params_dir.iterdir()):
        try:
            values[entry.name] = entry.read_text().strip()
        except OSError:
            values[entry.name] = "<unreadable>"

    return values


def add_mode(modes, seen, name, params):
    key = tuple(sorted(params.items()))
    if key in seen:
        return
    seen.add(key)
    modes.append({"name": name, "params": params})


def build_dma_modes(available_params):
    modes = []
    seen = set()
    has_align = "tx_align_128b" in available_params
    has_cyclic = "tx_use_cyclic" in available_params
    has_sram = "tx_use_sram" in available_params
    has_min_buf_count = "tx_min_buf_count" in available_params
    has_user_pages = "tx_use_user_pages" in available_params
    has_cache_user_pages = "tx_cache_user_pages" in available_params
    has_user_pages_min = "tx_user_pages_min_bytes" in available_params
    has_skip_cpu_sync = "tx_skip_cpu_sync" in available_params
    has_reuse_desc = "tx_reuse_desc" in available_params

    baseline = {}
    if has_align:
        baseline["tx_align_128b"] = 0
    if has_cyclic:
        baseline["tx_use_cyclic"] = 0
    if has_sram:
        baseline["tx_use_sram"] = 0
    if has_user_pages:
        baseline["tx_use_user_pages"] = 0
    if has_cache_user_pages:
        baseline["tx_cache_user_pages"] = 0
    if has_user_pages_min:
        baseline["tx_user_pages_min_bytes"] = DEFAULT_USERPAGES_MIN_BYTES
    if has_skip_cpu_sync:
        baseline["tx_skip_cpu_sync"] = 0
    if has_reuse_desc:
        baseline["tx_reuse_desc"] = 0
    if has_min_buf_count:
        baseline["tx_min_buf_count"] = 1
    add_mode(modes, seen, "baseline", baseline)

    buffered = dict(baseline)
    if has_min_buf_count:
        buffered["tx_min_buf_count"] = 4
        add_mode(modes, seen, "buffered", buffered)

    aligned = dict(buffered)
    if has_align:
        aligned["tx_align_128b"] = 1
    add_mode(modes, seen, "aligned", aligned)

    if has_sram:
        sram = dict(aligned)
        sram["tx_use_sram"] = 1
        add_mode(modes, seen, "sram", sram)

    if has_cyclic:
        cyclic = dict(aligned)
        cyclic["tx_use_cyclic"] = 1
        add_mode(modes, seen, "cyclic", cyclic)

    if has_user_pages:
        userpages = dict(aligned)
        userpages["tx_use_user_pages"] = 1
        if has_cache_user_pages:
            userpages["tx_cache_user_pages"] = 1
        if has_user_pages_min:
            userpages["tx_user_pages_min_bytes"] = DEFAULT_USERPAGES_MIN_BYTES
        add_mode(modes, seen, "userpages", userpages)

        if has_cache_user_pages:
            userpages_nocache = dict(userpages)
            userpages_nocache["tx_cache_user_pages"] = 0
            add_mode(modes, seen, "userpages_nocache", userpages_nocache)

            if has_skip_cpu_sync:
                userpages_nosync = dict(userpages)
                userpages_nosync["tx_skip_cpu_sync"] = 1
                add_mode(modes, seen, "userpages_nosync", userpages_nosync)

            if has_reuse_desc:
                userpages_reuse = dict(userpages)
                userpages_reuse["tx_reuse_desc"] = 1
                add_mode(modes, seen, "userpages_reuse", userpages_reuse)

                if has_skip_cpu_sync:
                    userpages_reuse_nosync = dict(userpages_reuse)
                    userpages_reuse_nosync["tx_skip_cpu_sync"] = 1
                    add_mode(
                        modes,
                        seen,
                        "userpages_reuse_nosync",
                        userpages_reuse_nosync,
                    )

    return modes


def build_pwm_modes(available_params):
    modes = []
    seen = set()

    baseline = {}
    if "latest_level_wins" in available_params:
        baseline["latest_level_wins"] = 0
    if "restart_on_reconfig" in available_params:
        baseline["restart_on_reconfig"] = 0
    add_mode(modes, seen, "baseline", baseline)

    latest_only = dict(baseline)
    if "latest_level_wins" in available_params:
        latest_only["latest_level_wins"] = 1
    add_mode(modes, seen, "latest-only", latest_only)

    restart_only = dict(baseline)
    if "restart_on_reconfig" in available_params:
        restart_only["restart_on_reconfig"] = 1
    add_mode(modes, seen, "restart-only", restart_only)

    optimized = dict(latest_only)
    if "restart_on_reconfig" in available_params:
        optimized["restart_on_reconfig"] = 1
    add_mode(modes, seen, "optimized", optimized)

    return modes


def module_arg_string(params):
    return " ".join(f"{name}={value}" for name, value in sorted(params.items()))


def remove_pwm_overlays(runner):
    proc = runner.run("sudo dtoverlay -l 2>/dev/null || true")
    for line in proc.stdout.splitlines():
        if "pwm-pio" not in line:
            continue
        overlay_id = line.split()[0].rstrip(":")
        runner.run(f"sudo dtoverlay -r {quote(overlay_id)} >/dev/null 2>&1 || true", check=False)


def unload_modules(runner, modules):
    for module in modules:
        runner.run(f"sudo rmmod {quote(module)} >/dev/null 2>&1 || true", check=False)


def unload_pio_clients(runner):
    modules = ["pwm_pio_rp1", "ws2812_pio_rp1"]
    if os.environ.get("UNLOAD_RP1_ADC") == "1":
        modules.append("rp1_adc")
    unload_modules(runner, modules)
    time.sleep(0.2)


def set_module_params(runner, module_name, params):
    for name, value in sorted(params.items()):
        runner.run(
            f"printf '%s\\n' {quote(value)} | sudo tee /sys/module/{quote(module_name)}/parameters/{quote(name)} >/dev/null"
        )


def load_module(runner, module_name, params, module_path=None):
    if module_path is None and (Path("/sys/module") / module_name).exists():
        if params:
            set_module_params(runner, module_name, params)
        return

    args = module_arg_string(params)
    if module_path:
        command = f"sudo insmod {quote(Path(module_path).resolve())}"
        if args:
            command = f"{command} {args}"
    else:
        command = f"sudo modprobe {quote(module_name)}"
        if args:
            command = f"{command} {args}"
    runner.run(command)


def wait_for_path(path, timeout_sec=10.0):
    deadline = time.monotonic() + timeout_sec
    probe = Path(path)

    while time.monotonic() < deadline:
        if probe.exists():
            return
        time.sleep(0.1)

    raise BenchError(f"timed out waiting for {path}")


def detect_pwm_chip_path():
    for compatible_path in sorted(Path("/sys/class/pwm").glob("pwmchip*/device/of_node/compatible")):
        try:
            compatible = compatible_path.read_text()
        except OSError:
            continue
        if "raspberrypi,pwm-pio-rp1" in compatible:
            return str(compatible_path.parents[2])
    return None


def ensure_device_idle(runner, path="/dev/pio0"):
    proc = runner.run(f"sudo fuser {quote(path)} 2>/dev/null || true", check=False)
    holders = proc.stdout.split()

    if holders:
        raise BenchError(
            f"{path} is busy (PIDs: {' '.join(holders)}); wait for the other benchmark thread to finish first"
        )


def ensure_rp1_control_stack(runner, mailbox_module_path=None, fw_module_path=None):
    load_module(runner, "rp1_mailbox", {}, mailbox_module_path)
    load_module(runner, "rp1_fw", {}, fw_module_path)
    time.sleep(float(os.environ.get("RP1_FW_SETTLE_SEC", "1")))


def reload_dma_stack(runner, params, module_path, mailbox_module_path=None, fw_module_path=None):
    remove_pwm_overlays(runner)
    unload_pio_clients(runner)

    if module_path is not None or mailbox_module_path is not None or fw_module_path is not None:
        unload_modules(runner, ["rp1_pio", "rp1_fw", "rp1_mailbox"])

    ensure_rp1_control_stack(runner, mailbox_module_path, fw_module_path)
    load_module(runner, "rp1_pio", params, module_path)
    wait_for_path("/dev/pio0")


def reload_pwm_stack(
    runner,
    params,
    pwm_module_path,
    gpio,
    rp1_pio_module_path=None,
    mailbox_module_path=None,
    fw_module_path=None,
):
    remove_pwm_overlays(runner)
    unload_pio_clients(runner)

    if rp1_pio_module_path is not None or mailbox_module_path is not None or fw_module_path is not None:
        unload_modules(runner, ["rp1_pio", "rp1_fw", "rp1_mailbox"])

    ensure_rp1_control_stack(runner, mailbox_module_path, fw_module_path)
    load_module(
        runner,
        "rp1_pio",
        {
            "tx_align_128b": 1,
            "tx_use_cyclic": 0,
            "tx_use_sram": 1,
        },
        rp1_pio_module_path,
    )
    wait_for_path("/dev/pio0")
    load_module(runner, "pwm_pio_rp1", params, pwm_module_path)
    runner.run(f"sudo dtoverlay pwm-pio gpio={int(gpio)}")
    time.sleep(1.0)


def reload_mailbox_stack(runner, args, label):
    remove_pwm_overlays(runner)
    modules = ["pwm_pio_rp1", "ws2812_pio_rp1", "rp1_pio", "rp1_fw", "rp1_mailbox"]
    if os.environ.get("UNLOAD_RP1_ADC") == "1":
        modules.insert(3, "rp1_adc")
    unload_modules(runner, modules)

    mailbox_module = getattr(args, f"{label}_rp1_mailbox")
    fw_module = getattr(args, f"{label}_rp1_fw")

    load_module(runner, "rp1_mailbox", {}, mailbox_module)
    load_module(runner, "rp1_fw", {}, fw_module)
    load_module(runner, "rp1_pio", {}, args.rp1_pio_module)


def ensure_tools_built(runner, build_pwm=False):
    runner.run(f"make -C {quote(PIO_DIR)}")
    if build_pwm:
        runner.run(f"make -C {quote(PWM_DIR)}")


def run_dma_trial(runner, args):
    ensure_device_idle(runner)
    cmd = [
        quote(PIO_DIR / "rp1_pio_dma_bench"),
        str(args.frequency_hz),
        str(args.out_count),
        str(args.xfer_size),
        str(args.duration_sec),
        str(args.buf_count),
        str(args.data_bytes),
    ]
    if args.dmactrl is not None:
        cmd.append(str(args.dmactrl))

    proc = runner.run(" ".join(cmd))
    result = parse_json_line(proc.stdout)
    result["stderr"] = proc.stderr.rstrip()
    return result


def run_pwm_trial(runner, args, chip_path):
    cmd = ["sudo", quote(PWM_DIR / "rp1_pio_pwm_sysfs_bench"), quote(chip_path)]
    cmd.extend([str(args.period_ns), str(args.duration_sec)])

    proc = runner.run(" ".join(cmd))
    result = parse_json_line(proc.stdout)
    result["stderr"] = proc.stderr.rstrip()
    return result


def run_mailbox_trial(runner, args):
    ensure_device_idle(runner, args.device)
    cmd = [
        quote(PIO_DIR / "rp1_pio_mailbox_bench"),
        str(args.iterations),
        str(args.warmup),
        quote(args.device),
    ]

    proc = runner.run(" ".join(cmd))
    result = parse_json_line(proc.stdout)
    result["stderr"] = proc.stderr.rstrip()
    return result


def report_header(command, extra=None):
    header = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "hostname": socket.gethostname(),
        "kernel": os.uname().release,
        "command": command,
    }
    if extra:
        header.update(extra)
    return header


def run_dma_suite(runner, args):
    if not args.skip_build:
        ensure_tools_built(runner)

    ensure_device_idle(runner)
    reload_dma_stack(
        runner,
        {},
        args.rp1_pio_module,
        args.rp1_mailbox_module,
        args.rp1_fw_module,
    )
    available_params = module_param_names("rp1_pio")
    modes = build_dma_modes(available_params)
    results = []

    for mode in modes:
        entry = {
            "mode": mode["name"],
            "requested_params": mode["params"],
        }
        try:
            reload_dma_stack(
                runner,
                mode["params"],
                args.rp1_pio_module,
                args.rp1_mailbox_module,
                args.rp1_fw_module,
            )
            entry["actual_params"] = module_param_values("rp1_pio")

            samples = []
            for _ in range(args.samples):
                samples.append(run_dma_trial(runner, args))
            entry["samples"] = samples
            entry["summary"] = summary_for(samples, "rate_MiBps")
        except BenchError as exc:
            entry["error"] = str(exc)
        results.append(entry)

    baseline = next(
        (
            result["summary"]["median"]
            for result in results
            if result["mode"] == "baseline" and "summary" in result
        ),
        None,
    )

    rows = [["mode", "median MiB/s", "mean MiB/s", "delta vs baseline"]]
    for result in results:
        if "summary" not in result:
            rows.append([result["mode"], "error", "", ""])
            continue

        summary = result["summary"]
        delta = delta_percent(summary["median"], baseline) if baseline is not None else None
        result["delta_vs_baseline_pct"] = delta
        rows.append(
            [
                result["mode"],
                f"{summary['median']:.2f}",
                f"{summary['mean']:.2f}",
                "n/a" if delta is None else f"{delta:+.1f}%",
            ]
        )

    print_table(rows)

    report = report_header(
        sys.argv,
        {
            "suite": "dma",
            "available_params": sorted(available_params),
            "benchmark_args": {
                "frequency_hz": args.frequency_hz,
                "out_count": args.out_count,
                "xfer_size": args.xfer_size,
                "duration_sec": args.duration_sec,
                "buf_count": args.buf_count,
                "data_bytes": args.data_bytes,
                "dmactrl": args.dmactrl,
                "samples": args.samples,
                "rp1_mailbox_module": args.rp1_mailbox_module,
                "rp1_fw_module": args.rp1_fw_module,
                "rp1_pio_module": args.rp1_pio_module,
            },
            "results": results,
        },
    )

    return report


def run_pwm_suite(runner, args):
    if not args.skip_build:
        ensure_tools_built(runner, build_pwm=True)

    ensure_device_idle(runner)
    reload_pwm_stack(
        runner,
        {},
        args.pwm_module,
        args.gpio,
        args.rp1_pio_module,
        args.rp1_mailbox_module,
        args.rp1_fw_module,
    )
    available_params = module_param_names("pwm_pio_rp1")
    modes = build_pwm_modes(available_params)
    results = []

    for mode in modes:
        entry = {
            "mode": mode["name"],
            "requested_params": mode["params"],
        }
        try:
            reload_pwm_stack(
                runner,
                mode["params"],
                args.pwm_module,
                args.gpio,
                args.rp1_pio_module,
                args.rp1_mailbox_module,
                args.rp1_fw_module,
            )
            chip_path = args.chip_path or detect_pwm_chip_path()
            if chip_path is None:
                raise BenchError("could not locate RP1 PIO PWM chip under /sys/class/pwm")
            entry["actual_params"] = module_param_values("pwm_pio_rp1")
            entry["rp1_pio_params"] = module_param_values("rp1_pio")
            entry["chip_path"] = chip_path

            samples = []
            for _ in range(args.samples):
                samples.append(run_pwm_trial(runner, args, chip_path))
            entry["samples"] = samples
            entry["summary"] = summary_for(samples, "updates_per_sec")
        except BenchError as exc:
            entry["error"] = str(exc)
        results.append(entry)

    baseline = next(
        (
            result["summary"]["median"]
            for result in results
            if result["mode"] == "baseline" and "summary" in result
        ),
        None,
    )

    rows = [["mode", "median updates/s", "mean updates/s", "delta vs baseline"]]
    for result in results:
        if "summary" not in result:
            rows.append([result["mode"], "error", "", ""])
            continue

        summary = result["summary"]
        delta = delta_percent(summary["median"], baseline) if baseline is not None else None
        result["delta_vs_baseline_pct"] = delta
        rows.append(
            [
                result["mode"],
                f"{summary['median']:.1f}",
                f"{summary['mean']:.1f}",
                "n/a" if delta is None else f"{delta:+.1f}%",
            ]
        )

    print_table(rows)

    report = report_header(
        sys.argv,
        {
            "suite": "pwm",
            "available_params": sorted(available_params),
            "benchmark_args": {
                "gpio": args.gpio,
                "chip_path": args.chip_path,
                "period_ns": args.period_ns,
                "duration_sec": args.duration_sec,
                "samples": args.samples,
                "rp1_mailbox_module": args.rp1_mailbox_module,
                "rp1_fw_module": args.rp1_fw_module,
                "rp1_pio_module": args.rp1_pio_module,
                "pwm_module": args.pwm_module,
            },
            "results": results,
        },
    )

    return report


def run_mailbox_suite(runner, args):
    if not args.skip_build:
        ensure_tools_built(runner)

    ensure_device_idle(runner, args.device)
    results = []
    for label in ("baseline", "patched"):
        entry = {"label": label}
        try:
            reload_mailbox_stack(runner, args, label)
            entry["stack"] = {
                "rp1_mailbox": str(getattr(args, f"{label}_rp1_mailbox") or "modprobe rp1_mailbox"),
                "rp1_fw": str(getattr(args, f"{label}_rp1_fw") or "modprobe rp1_fw"),
                "rp1_pio": str(args.rp1_pio_module or "modprobe rp1_pio"),
            }

            samples = []
            for _ in range(args.samples):
                samples.append(run_mailbox_trial(runner, args))
            entry["samples"] = samples
            entry["summary"] = {
                "calls_per_sec": summary_for(samples, "calls_per_sec"),
                "lat_avg_ns": summary_for(samples, "lat_avg_ns"),
                "lat_p95_ns": summary_for(samples, "lat_p95_ns"),
            }
        except BenchError as exc:
            entry["error"] = str(exc)
        results.append(entry)

    baseline_calls = next(
        (
            result["summary"]["calls_per_sec"]["median"]
            for result in results
            if result["label"] == "baseline" and "summary" in result
        ),
        None,
    )
    baseline_p95 = next(
        (
            result["summary"]["lat_p95_ns"]["median"]
            for result in results
            if result["label"] == "baseline" and "summary" in result
        ),
        None,
    )

    rows = [
        [
            "label",
            "median calls/s",
            "median p95 ns",
            "calls delta",
            "p95 delta",
        ]
    ]
    for result in results:
        if "summary" not in result:
            rows.append([result["label"], "error", "", "", ""])
            continue

        calls = result["summary"]["calls_per_sec"]["median"]
        p95 = result["summary"]["lat_p95_ns"]["median"]
        calls_delta = delta_percent(calls, baseline_calls) if baseline_calls is not None else None
        p95_delta = delta_percent(p95, baseline_p95) if baseline_p95 is not None else None
        result["calls_delta_vs_baseline_pct"] = calls_delta
        result["lat_p95_delta_vs_baseline_pct"] = p95_delta
        rows.append(
            [
                result["label"],
                f"{calls:.1f}",
                f"{p95:.1f}",
                "n/a" if calls_delta is None else f"{calls_delta:+.1f}%",
                "n/a" if p95_delta is None else f"{p95_delta:+.1f}%",
            ]
        )

    print_table(rows)

    report = report_header(
        sys.argv,
        {
            "suite": "mailbox",
            "benchmark_args": {
                "iterations": args.iterations,
                "warmup": args.warmup,
                "device": args.device,
                "samples": args.samples,
            },
            "results": results,
        },
    )

    return report


def write_report(report, path):
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Run RP1 PIO/PWM benchmark comparisons on a Raspberry Pi 5."
    )
    parser.add_argument("--json", help="write the full report to this path")
    parser.add_argument("--verbose", action="store_true", help="print shell commands as they run")

    subparsers = parser.add_subparsers(dest="suite", required=True)

    dma = subparsers.add_parser("dma", help="compare RP1 PIO DMA modes")
    dma.add_argument("--samples", type=int, default=3)
    dma.add_argument("--frequency-hz", type=float, default=200000000.0)
    dma.add_argument("--out-count", type=int, default=32)
    dma.add_argument("--xfer-size", type=int, default=65532)
    dma.add_argument("--duration-sec", type=float, default=1.0)
    dma.add_argument("--buf-count", type=int, default=1)
    dma.add_argument("--data-bytes", type=int, default=4194304)
    dma.add_argument("--dmactrl", type=lambda value: int(value, 0))
    dma.add_argument("--rp1-mailbox-module", help="optional .ko path to insmod instead of modprobe rp1_mailbox")
    dma.add_argument("--rp1-fw-module", help="optional .ko path to insmod instead of modprobe rp1_fw")
    dma.add_argument("--rp1-pio-module", help="optional .ko path to insmod instead of modprobe rp1_pio")
    dma.add_argument("--skip-build", action="store_true")

    pwm = subparsers.add_parser("pwm", help="compare RP1 PIO PWM modes")
    pwm.add_argument("--samples", type=int, default=3)
    pwm.add_argument("--gpio", type=int, default=4)
    pwm.add_argument("--chip-path")
    pwm.add_argument("--period-ns", type=int, default=10000000)
    pwm.add_argument("--duration-sec", type=float, default=1.0)
    pwm.add_argument("--rp1-mailbox-module", help="optional .ko path to insmod instead of modprobe rp1_mailbox")
    pwm.add_argument("--rp1-fw-module", help="optional .ko path to insmod instead of modprobe rp1_fw")
    pwm.add_argument("--rp1-pio-module", help="optional .ko path to insmod instead of modprobe rp1_pio")
    pwm.add_argument("--pwm-module", help="optional .ko path to insmod instead of modprobe pwm_pio_rp1")
    pwm.add_argument("--skip-build", action="store_true")

    mailbox = subparsers.add_parser("mailbox", help="compare RP1 mailbox/firmware module pairs")
    mailbox.add_argument("--samples", type=int, default=3)
    mailbox.add_argument("--iterations", type=int, default=40000)
    mailbox.add_argument("--warmup", type=int, default=2000)
    mailbox.add_argument("--device", default="/dev/pio0")
    mailbox.add_argument("--baseline-rp1-fw", required=True)
    mailbox.add_argument("--patched-rp1-fw", required=True)
    mailbox.add_argument("--baseline-rp1-mailbox")
    mailbox.add_argument("--patched-rp1-mailbox")
    mailbox.add_argument("--rp1-pio-module", help="optional .ko path to insmod instead of modprobe rp1_pio")
    mailbox.add_argument("--skip-build", action="store_true")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    runner = BenchRunner(args.verbose)

    if args.suite == "dma":
        report = run_dma_suite(runner, args)
    elif args.suite == "pwm":
        report = run_pwm_suite(runner, args)
    else:
        report = run_mailbox_suite(runner, args)

    if args.json:
        write_report(report, args.json)


if __name__ == "__main__":
    main()
