#!/usr/bin/env python3
"""Emit a JSON debug bundle for RP1 HUB75 measurement results."""

import argparse
import json
import platform
import re
import subprocess
import sys
from pathlib import Path

import rp1_hub75_stability_check as stability


REMOTE_STATUS_RE = re.compile(r"status=(0x[0-9a-fA-F]+)")
REMOTE_BIN_RE = re.compile(r"loading (?P<bin>\S+) to")
REMOTE_SEED_RE = re.compile(r"seeded-(?P<seed_type>rgb6-bytes|state32) (?P<seed>.+)")


def read_text(path: Path) -> str:
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def git_value(args: list[str]) -> str | None:
    try:
        proc = subprocess.run(
            ["git", *args],
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return proc.stdout.strip()


def measurement_summary(path: Path) -> dict:
    item = stability.parse_measurement(path)
    remote = read_text(path / "remote.txt")
    status = REMOTE_STATUS_RE.search(remote)
    loaded_bin = REMOTE_BIN_RE.search(remote)
    seed = REMOTE_SEED_RE.search(remote)

    return {
        "path": str(path),
        "loaded_bin": loaded_bin.group("bin") if loaded_bin else None,
        "status_magic": status.group(1) if status else None,
        "seed_type": seed.group("seed_type") if seed else None,
        "seed": seed.group("seed") if seed else None,
        "remote_verdict": item.remote_verdict,
        "per_panel_fps": item.per_panel_fps,
        "aggregate_fps": item.aggregate_fps,
        "clk_high_ns": item.clk_high_ns.__dict__ if item.clk_high_ns else None,
        "clk_low_ns": item.clk_low_ns.__dict__ if item.clk_low_ns else None,
        "clk_in_row_ns": item.clk_in_row_ns.__dict__ if item.clk_in_row_ns else None,
        "in_row_rise_over_100": item.in_row_rise_over_100,
        "in_row_high_over_100": item.in_row_high_over_100,
        "in_row_low_over_100": item.in_row_low_over_100,
        "non_nominal_clk_rows": item.non_nominal_clk_rows,
        "edge_ratios": item.edge_ratios,
        "control_verdict": item.control_verdict,
        "control_ints": item.control_ints,
        "control_floats": item.control_floats,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("measurement_root")
    parser.add_argument("--candidate")
    parser.add_argument("--target", default="michael@totem1.local")
    parser.add_argument("--note", action="append", default=[])
    parser.add_argument("--output", help="write JSON to this path instead of stdout")
    args = parser.parse_args()

    root = Path(args.measurement_root)
    paths = stability.find_measurements(root)
    if not paths:
        print(f"no measurements under {root}", file=sys.stderr)
        return 1

    measurements = [measurement_summary(path) for path in paths]
    fps_values = [item["per_panel_fps"] for item in measurements]
    bundle = {
        "schema": "rp1-hub75-debug-bundle-v1",
        "measurement_root": str(root),
        "candidate": args.candidate,
        "target": args.target,
        "notes": args.note,
        "host": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
        },
        "git": {
            "head": git_value(["rev-parse", "HEAD"]),
            "branch": git_value(["branch", "--show-current"]),
            "dirty": bool(git_value(["status", "--porcelain"])),
        },
        "summary": {
            "runs": len(measurements),
            "per_panel_fps_min": min(fps_values),
            "per_panel_fps_max": max(fps_values),
            "per_panel_fps_span": max(fps_values) - min(fps_values),
            "all_remote_pass": all(item["remote_verdict"] == "PASS" for item in measurements),
            "all_control_pass": all(item["control_verdict"] == "PASS" for item in measurements),
            "all_clock_counts_nominal": all(item["non_nominal_clk_rows"] == 0 for item in measurements),
        },
        "measurements": measurements,
    }

    text = json.dumps(bundle, indent=2, sort_keys=True)
    if args.output:
        Path(args.output).write_text(text + "\n")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
